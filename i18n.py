"""表示言語(日本語/英語)の文字列表。GUI とトレイメニューが使う。

ログ(logger)の文言は調査用のため日本語のまま。
"""

LANG_JA = "ja"
LANG_EN = "en"
LANGUAGES = {LANG_JA: "日本語", LANG_EN: "English"}
DEFAULT_LANGUAGE = LANG_JA

STRINGS = {
    "app_title": {"ja": "カレンダー壁紙メーカー", "en": "Calendar Wallpaper Maker"},
    "tab_today": {"ja": "本日の表示", "en": "Today"},
    "tab_calendar": {"ja": "カレンダー(年月指定)", "en": "Calendar (pick month)"},
    "select_image": {"ja": "画像を選択...", "en": "Choose image..."},
    "no_image": {"ja": "(画像未選択: 標準の背景を使用)", "en": "(No image: using default background)"},
    "save_as": {"ja": "名前を付けて保存...", "en": "Save as..."},
    "set_wallpaper": {"ja": "壁紙に設定", "en": "Set as wallpaper"},
    "year": {"ja": "年:", "en": "Year:"},
    "month": {"ja": "月:", "en": "Month:"},
    "resolution": {"ja": "解像度:", "en": "Resolution:"},
    "format": {"ja": "出力形式:", "en": "Format:"},
    "calendar_style": {"ja": "カレンダーの形式:", "en": "Calendar style:"},
    "layout_horizontal": {"ja": "横一列", "en": "Single row"},
    "layout_weekly_grid": {"ja": "週ごとグリッド", "en": "Weekly grid"},
    "layout_today": {"ja": "本日の表示", "en": "Today"},
    "overlay": {"ja": "カレンダー背景の濃さ:", "en": "Calendar background opacity:"},
    "font": {"ja": "フォント:", "en": "Font:"},
    "font_size": {"ja": "曜日・日付のサイズ:", "en": "Weekday/date size:"},
    "stroke": {"ja": "黒縁取り(白背景対策)", "en": "Black outline (for light backgrounds)"},
    "preview_placeholder": {"ja": "ここにプレビューが表示されます", "en": "Preview appears here"},
    "tray_resident": {"ja": "閉じたらタスクトレイに常駐", "en": "Keep running in the system tray when closed"},
    "pystray_missing": {"ja": "(pystray未導入)", "en": "(pystray not installed)"},
    "autostart": {"ja": "PC起動時に自動で起動(壁紙も更新)", "en": "Start with the PC (and update the wallpaper)"},
    "language": {"ja": "言語:", "en": "Language:"},
    "weather_location": {"ja": "天気の場所:", "en": "Weather location:"},
    "weather_auto": {"ja": "現在地(自動)", "en": "Current location (auto)"},
    "weather_loading": {"ja": "取得中...", "en": "Loading..."},
    "weather_search": {"ja": "検索", "en": "Search"},
    "weather_searching": {"ja": "検索中...", "en": "Searching..."},
    "weather_use_as_is": {"ja": "「{name}」のまま使う", "en": "Use \"{name}\" as typed"},
    "weather_place_device": {
        "ja": "取得地点: {place}(Windowsの位置情報)", "en": "Weather for: {place} (Windows location)"},
    "weather_place_ip": {
        "ja": "取得地点: {place}(IPアドレスから推定)", "en": "Weather for: {place} (estimated from IP address)"},
    "weather_place": {"ja": "取得地点: {place}", "en": "Weather for: {place}"},
    "weather_failed": {
        "ja": "取得できません(場所名か接続を確認)",
        "en": "Unavailable (check the place name or connection)",
    },
    "tray_open": {"ja": "開く", "en": "Open"},
    "tray_refresh": {"ja": "今日の壁紙を更新して適用", "en": "Update and apply today's wallpaper"},
    "tray_quit": {"ja": "終了", "en": "Quit"},
    "dlg_choose_image": {"ja": "壁紙にする画像を選択してください", "en": "Choose an image for the wallpaper"},
    "dlg_save_to": {"ja": "保存先を選択してください", "en": "Choose where to save"},
    "err_title": {"ja": "エラー", "en": "Error"},
    "err_image": {"ja": "画像エラー", "en": "Image error"},
    "err_date": {"ja": "日付エラー", "en": "Date error"},
    "err_preview": {"ja": "プレビューの生成に失敗しました。", "en": "Failed to generate the preview."},
    "err_save_title": {"ja": "保存エラー", "en": "Save error"},
    "err_save": {"ja": "画像の保存に失敗しました。", "en": "Failed to save the image."},
    "saved_title": {"ja": "保存完了", "en": "Saved"},
    "saved": {"ja": "保存しました:\n{path}", "en": "Saved:\n{path}"},
    "autostart_title": {"ja": "自動起動", "en": "Autostart"},
    "autostart_failed": {"ja": "設定に失敗しました: {exc}", "en": "Could not change the setting: {exc}"},
    "wp_title": {"ja": "壁紙に設定", "en": "Set as wallpaper"},
    "wp_done": {"ja": "壁紙に設定しました。", "en": "Wallpaper updated."},
    "wp_failed": {"ja": "壁紙の更新に失敗しました:\n{exc}", "en": "Failed to update the wallpaper:\n{exc}"},
    "wp_not_applied": {
        "ja": "画像は保存しましたが、壁紙への設定に失敗しました。\n手動で設定してください:\n{path}",
        "en": "The image was saved, but setting it as the wallpaper failed.\nPlease set it manually:\n{path}",
    },
}

_language = DEFAULT_LANGUAGE


def set_language(lang: str) -> None:
    global _language
    _language = lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def get_language() -> str:
    return _language


def t(key: str, **fmt) -> str:
    """現在の言語の文字列を返す。未登録キーはキー名をそのまま返す(表示崩れより気付きやすい)。"""
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_language) or entry[DEFAULT_LANGUAGE]
    return text.format(**fmt) if fmt else text
