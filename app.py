"""カレンダー壁紙メーカー: GUIエントリーポイント。

画像選択・年月選択(カレンダー選択)にGUIを使用し、
画像を16:9へ加工したうえで下部にカレンダーを描画して保存する。
出力の透過度・フォーマット(PNG/JPEG)・解像度もGUIから選択できる。
"""

import datetime
import logging
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

from constants import (
    APP_VERSION,
    IMAGE_FILE_TYPES,
    YEAR_MIN,
    YEAR_MAX,
    CELL_FONT_SIZE_REFERENCE_HEIGHT,
    PREVIEW_MAX_WIDTH,
    PREVIEW_MAX_HEIGHT,
    MONTH_NAMES_EN,
    RESOLUTION_PRESETS,
    DEFAULT_RESOLUTION_LABEL,
    OUTPUT_FORMATS,
    DEFAULT_OUTPUT_FORMAT,
    FORMAT_JPEG,
    FORMAT_EXTENSIONS,
    FORMAT_FILE_TYPES,
    JPEG_SAVE_QUALITY,
    OVERLAY_ALPHA_DEFAULT,
    OVERLAY_ALPHA_MIN,
    OVERLAY_ALPHA_MAX,
    CALENDAR_LAYOUTS,
    LAYOUT_LABELS,
    DEFAULT_LAYOUT,
    LAYOUT_TODAY,
    CELL_FONT_SIZE_MIN,
    CELL_FONT_SIZE_MAX,
    CELL_FONT_SIZE_DEFAULT,
    DEFAULT_FONT_FAMILY,
    DEFAULT_WEATHER_LOCATION,
    WEATHER_LOCATION_AUTO,
    WEATHER_LOCATION_MAX_LENGTH,
    WEATHER_LOCATION_PRESETS,
    STROKE_ENABLED_DEFAULT,
)
from image_processor import load_image, fit_to_16_9, ImageLoadError
from calendar_renderer import draw_calendar, InvalidCalendarDateError
from font_utils import list_available_font_families
from weather import fetch_weather_detailed
from geolocation import get_device_coordinates, search_places
from cli import _get_default_background
import tray_support
from i18n import t, set_language, get_language, LANGUAGES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

WALLPAPER_OUTPUT_PATH = os.path.expanduser("~/calendar_wallpaper.png")  # daily_wallpaper.py と同じ
DATE_CHECK_INTERVAL_MS = 60 * 1000  # 日付変更・天気の取り直しを確認する間隔(スリープ復帰後もこの間隔で気づく)
WEATHER_REFRESH_INTERVAL = datetime.timedelta(hours=3)  # 天気を取り直し、壁紙にも反映する間隔
REFRESH_RETRY_INTERVAL = datetime.timedelta(minutes=5)  # 天気取得などに失敗したとき再試行する間隔

RESOLUTION_LABEL_TO_SIZE = {label: (w, h) for label, w, h in RESOLUTION_PRESETS}


class CalendarWallpaperApp(tk.Tk):
    def __init__(self, start_in_tray: bool = False, event_queue: queue.Queue | None = None):
        super().__init__()
        self._i18n: list = []  # 言語切替で更新する (widget, option, key or callable)
        self._settings = tray_support.load_settings()
        set_language(self._settings.get("language", "ja"))
        self.title(f"{t('app_title')} v{APP_VERSION}")
        _apply_window_icon(self)
        self.resizable(True, True)
        self.columnconfigure(0, weight=1)

        self._source_image_path: str | None = None
        self._rendered_image: Image.Image | None = None
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._font_families = list_available_font_families()

        saved_location = self._settings.get("weather_location")
        self._weather_location: str = (
            saved_location if isinstance(saved_location, str) else DEFAULT_WEATHER_LOCATION)
        saved_label = self._settings.get("weather_location_label")
        self._weather_location_label: str = saved_label if isinstance(saved_label, str) else ""
        self._place_query: str | None = None  # 検索中の地名
        self._weather_status = ("weather_loading", {})  # (i18nキー, 引数)
        self._weather_data: dict | None = None
        self._weather_fetched_at: datetime.datetime | None = None  # _weather_data を取得した日時
        self._refresh_running = False
        self._refresh_apply = False  # 取得完了後に壁紙も適用するか
        self._last_refresh_at: datetime.datetime | None = None
        self._tray_icon = None
        self._tray_events: queue.Queue = event_queue if event_queue is not None else queue.Queue()
        self._last_applied_date: datetime.date | None = None
        self._last_applied_is_today_layout = False

        self._build_widgets()
        self._save_button.configure(state="normal")
        saved_image = self._settings.get("background_image")
        if isinstance(saved_image, str) and os.path.isfile(saved_image):
            self._source_image_path = saved_image
            self._path_label.configure(text=saved_image)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # 前回「本日の表示」を壁紙にしていれば、手動起動でも最新の内容で適用し直す
        self._start_refresh(apply=self._settings.get("today_wallpaper_applied") is True)
        self._update_preview()

        self._poll_tray_events()
        if self._tray_resident_var.get() or start_in_tray:
            self._ensure_tray()
        if start_in_tray:
            if self._tray_icon is not None:
                self.withdraw()
            self._refresh_wallpaper_async()
        self.after(DATE_CHECK_INTERVAL_MS, self._check_date_changed)

    # ---- タスクトレイ常駐 / 自動起動 ----

    def _ensure_tray(self):
        if self._tray_icon is not None or not tray_support.tray_available():
            return
        icon = tray_support.create_tray_icon(
            on_open=lambda: self._tray_events.put("open"),
            on_refresh=lambda: self._tray_events.put("refresh"),
            on_quit=lambda: self._tray_events.put("quit"),
        )
        if icon is None:
            return
        try:
            icon.run_detached()
        except Exception:
            logger.exception("タスクトレイの起動に失敗しました。")
            return
        self._tray_icon = icon

    def _stop_tray(self):
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                logger.exception("タスクトレイの停止に失敗しました。")
            self._tray_icon = None

    def _poll_tray_events(self):
        # pystray のコールバックは別スレッドで呼ばれるため、キュー経由でTk側で処理する
        try:
            while True:
                event = self._tray_events.get_nowait()
                if isinstance(event, tuple):  # (種類, 引数...) 別スレッドからの結果
                    handler = {"weather": self._on_weather_fetched, "places": self._on_places_found}[event[0]]
                    handler(*event[1:])
                elif event == "open":
                    self.deiconify()
                    self.lift()
                elif event == "refresh":
                    self._refresh_wallpaper_async()
                elif event == "quit":
                    self._quit()
                    return
        except queue.Empty:
            pass
        self.after(300, self._poll_tray_events)

    def _on_close(self):
        if self._tray_resident_var.get() and self._tray_icon is not None:
            self.withdraw()  # トレイに常駐して終了しない
        else:
            self._quit()

    def _quit(self):
        self._stop_tray()
        self.destroy()

    def _on_tray_option_changed(self):
        resident = bool(self._tray_resident_var.get())
        self._settings["tray_resident"] = resident
        tray_support.save_settings(self._settings)
        if resident:
            self._ensure_tray()
        else:
            self._stop_tray()

    def _on_autostart_changed(self):
        enabled = bool(self._autostart_var.get())
        try:
            tray_support.set_autostart(enabled)
        except Exception as exc:
            logger.exception("自動起動の設定に失敗しました。")
            messagebox.showerror(t("autostart_title"), t("autostart_failed", exc=exc))
            self._autostart_var.set(tray_support.is_autostart_enabled())
            return
        if enabled and not self._tray_resident_var.get() and tray_support.tray_available():
            # 自動起動時はウィンドウを出さずトレイに常駐させるため、常駐も有効にする
            self._tray_resident_var.set(True)
            self._on_tray_option_changed()

    def _refresh_wallpaper_async(self):
        """天気を取得し直して今日の壁紙を生成・適用する(トレイ/起動時/日付変更時)。"""
        self._start_refresh(apply=True)

    def _start_refresh(self, apply: bool):
        """天気を別スレッドで取得する。結果はキュー経由でTk側の _on_weather_fetched が受け取る。"""
        self._refresh_apply = self._refresh_apply or apply
        if self._refresh_running:
            return  # 取得中のものが終わった時点で apply も反映される
        self._refresh_running = True
        self._last_refresh_at = datetime.datetime.now()
        location = self._weather_location

        def work():
            data = None
            status_key = "weather_place"
            try:
                target = location
                if location == WEATHER_LOCATION_AUTO:
                    # Windowsの位置情報を優先し、使えなければ接続元IPからの推定(空文字)に任せる
                    target = get_device_coordinates() or WEATHER_LOCATION_AUTO
                    status_key = "weather_place_device" if target else "weather_place_ip"
                data = fetch_weather_detailed(location=target)
            except Exception:
                logger.exception("天気の取得に失敗しました。")
            self._tray_events.put(("weather", data, location, status_key))
        threading.Thread(target=work, daemon=True).start()

    def _on_weather_fetched(self, data: dict | None, location: str, status_key: str = "weather_place"):
        self._refresh_running = False
        if location != self._weather_location:  # 取得中に場所が変わった: 結果を捨てて取り直す
            self._start_refresh(apply=False)
            return
        apply, self._refresh_apply = self._refresh_apply, False
        now = datetime.datetime.now()
        # 取得失敗時は全項目Noneの辞書が返るため、中身があるときだけ採用する
        fetched = bool(data) and any(value is not None for value in data.values())
        if fetched:
            self._weather_data = data
            self._weather_fetched_at = now
            place = data.get("place") or self._weather_location_text()
            self._set_weather_status(status_key, place=place)
        elif self._weather_fetched_at is None or self._weather_fetched_at.date() != now.date():
            self._weather_data = None  # 前日の天気を今日の天気として出さない
            self._set_weather_status("weather_failed")
        # 「本日の表示」を適用済みなら、天気を取り直すたびに壁紙も作り直す
        if apply or (fetched and self._last_applied_is_today_layout):
            self._apply_today_wallpaper()
        else:
            self._update_preview()

    def _set_weather_status(self, key: str, **fmt):
        self._weather_status = (key, fmt)
        if self._place_query is None:  # 地名の検索中は「検索中...」を残す
            self._show_weather_status()

    def _show_weather_status(self):
        key, fmt = self._weather_status
        self._weather_status_label.configure(text=t(key, **fmt))

    def _weather_location_text(self) -> str:
        return self._weather_location_label or self._weather_location or t("weather_auto")

    def _weather_location_input(self) -> str:
        return " ".join(self._weather_location_var.get().split())[:WEATHER_LOCATION_MAX_LENGTH]

    def _on_weather_location_selected(self, _event=None):
        """一覧(現在地・候補の都市)から選んだとき。"""
        text = self._weather_location_input()
        self._set_weather_location(WEATHER_LOCATION_AUTO if text == t("weather_auto") else text)

    def _on_weather_location_search(self, _event=None):
        """入力された地名を世界中から検索する。結果は _on_places_found が受け取る。"""
        text = self._weather_location_input()
        if not text or text == self._weather_location_text():  # 空欄・変更なしは取り消しとみなす
            self._place_query = None
            self._weather_location_var.set(self._weather_location_text())
            self._show_weather_status()
            return
        if text == t("weather_auto") or text in WEATHER_LOCATION_PRESETS:
            self._on_weather_location_selected()
            return
        self._place_query = text
        self._weather_status_label.configure(text=t("weather_searching"))
        language = get_language()

        def work():
            places = []
            try:
                places = search_places(text, language)
            except Exception:
                logger.exception("地名検索に失敗しました。")
            self._tray_events.put(("places", text, places))
        threading.Thread(target=work, daemon=True).start()

    def _on_places_found(self, query: str, places: list[tuple[str, str]]):
        if query != self._place_query:
            return  # 検索中に別の場所が選ばれた・別の検索が始まった
        self._place_query = None
        self._show_weather_status()
        if not places:  # 候補なし・検索の失敗: 入力された名前のまま天気サイトに任せる
            self._set_weather_location(query)
            return
        menu = self._place_menu
        menu.delete(0, "end")
        for label, coordinates in places:
            menu.add_command(
                label=label, command=lambda c=coordinates, n=label: self._set_weather_location(c, n))
        menu.add_separator()
        menu.add_command(
            label=t("weather_use_as_is", name=query), command=lambda: self._set_weather_location(query))
        combo = self._weather_location_combo
        try:
            menu.tk_popup(combo.winfo_rootx(), combo.winfo_rooty() + combo.winfo_height())
        finally:
            menu.grab_release()

    def _set_weather_location(self, location: str, label: str = ""):
        """天気の場所を変える。location は地名か "緯度,経度"、label は画面に出す名前。"""
        self._place_query = None
        changed = location != self._weather_location
        self._weather_location = location
        self._weather_location_label = label
        self._weather_location_var.set(self._weather_location_text())
        if not changed:
            self._show_weather_status()
            return
        self._settings["weather_location"] = location
        self._settings["weather_location_label"] = label
        tray_support.save_settings(self._settings)
        # 前の場所の天気は出さず、取り直す(「本日の表示」を適用済みなら壁紙も更新される)
        self._weather_data = None
        self._weather_fetched_at = None
        self._set_weather_status("weather_loading")
        self._update_preview()
        self._start_refresh(apply=False)

    def _apply_today_wallpaper(self, force_today: bool = True, notify: bool = False) -> bool:
        """壁紙を生成してデスクトップに適用する。

        force_today=True: 常に「本日の表示」で作る(トレイ・起動時・日付変更時)。
        force_today=False: 今開いているタブの表示で作る(「壁紙に設定」ボタン)。
        どちらも、選択済みの背景画像があればそれを使う。
        """
        try:
            width, height = self._get_selected_resolution()
            image = self._render(width, height, force_today=force_today)
            image.save(WALLPAPER_OUTPUT_PATH, format="PNG")
            ok = tray_support.apply_wallpaper_file(WALLPAPER_OUTPUT_PATH)
            self._last_applied_date = datetime.date.today()
            self._last_applied_is_today_layout = force_today or self._is_today_tab()
            if self._settings.get("today_wallpaper_applied") is not self._last_applied_is_today_layout:
                self._settings["today_wallpaper_applied"] = self._last_applied_is_today_layout
                tray_support.save_settings(self._settings)
            logger.info("壁紙を更新しました(適用=%s): %s", ok, WALLPAPER_OUTPUT_PATH)
            self._update_preview()
        except Exception as exc:
            logger.exception("壁紙の更新に失敗しました。")
            if notify:
                messagebox.showerror(t("wp_title"), t("wp_failed", exc=exc))
            return False
        if notify:
            if ok:
                messagebox.showinfo(t("wp_title"), t("wp_done"))
            else:
                messagebox.showwarning(
                    t("wp_title"),
                    t("wp_not_applied", path=WALLPAPER_OUTPUT_PATH),
                )
        return ok

    def _on_apply_now(self):
        self._apply_today_wallpaper(force_today=False, notify=True)

    def _check_date_changed(self):
        # 常駐中に日付が変わったら壁紙を更新し、天気が未取得・古いなら取り直す
        now = datetime.datetime.now()
        date_changed = (self._tray_icon is not None and self._last_applied_date is not None
                        and self._last_applied_date != now.date())
        fetched_at = self._weather_fetched_at
        weather_stale = (fetched_at is None or fetched_at.date() != now.date()
                         or now - fetched_at >= WEATHER_REFRESH_INTERVAL)
        # 前回の試行が今日なら、再試行まで間隔を空ける(時計が戻った場合は待たない)
        waiting = (self._last_refresh_at is not None
                   and self._last_refresh_at.date() == now.date()
                   and datetime.timedelta(0) <= now - self._last_refresh_at < REFRESH_RETRY_INTERVAL)
        if (date_changed or weather_stale) and not waiting:
            self._start_refresh(apply=date_changed)
        self.after(DATE_CHECK_INTERVAL_MS, self._check_date_changed)

    def _tx(self, widget, spec, option: str = "text"):
        """widget の文字を言語切替に追従させる(spec は文字列キー、または文字列を返す関数)。"""
        self._i18n.append((widget, option, spec))
        widget.configure(**{option: spec() if callable(spec) else t(spec)})
        return widget

    def _apply_language(self):
        self.title(f"{t('app_title')} v{APP_VERSION}")
        for widget, option, spec in self._i18n:
            widget.configure(**{option: spec() if callable(spec) else t(spec)})
        self._weather_location_combo.configure(values=[t("weather_auto"), *WEATHER_LOCATION_PRESETS])
        self._weather_location_var.set(self._weather_location_text())
        for i, key in enumerate(("tab_today", "tab_calendar")):
            self._notebook.tab(i, text=t(key))
        self._preview_canvas.itemconfigure(self._preview_placeholder_text_id, text=t("preview_placeholder"))
        if self._tray_icon is not None:  # トレイのメニューも作り直す
            self._stop_tray()
            self._ensure_tray()

    def _on_language_changed(self, _event=None):
        label_to_code = {v: k for k, v in LANGUAGES.items()}
        set_language(label_to_code.get(self._language_var.get(), "ja"))
        self._settings["language"] = get_language()
        tray_support.save_settings(self._settings)
        self._apply_language()

    def _build_widgets(self):
        today = datetime.date.today()

        top_frame = ttk.Frame(self, padding=10)
        top_frame.grid(row=0, column=0, sticky="ew")
        top_frame.columnconfigure(1, weight=1)

        self._select_button = self._tx(ttk.Button(
            top_frame, command=self._on_select_image
        ), "select_image")
        self._select_button.grid(row=0, column=0, padx=(0, 10))

        self._path_label = self._tx(
            ttk.Label(top_frame),
            lambda: self._source_image_path or t("no_image"))
        self._path_label.grid(row=0, column=1, sticky="w")

        self._save_button = self._tx(ttk.Button(
            top_frame, command=self._on_save,
            state="disabled",
        ), "save_as")
        self._save_button.grid(row=0, column=2, sticky="ne")

        self._apply_button = self._tx(ttk.Button(
            top_frame, command=self._on_apply_now,
        ), "set_wallpaper")
        self._apply_button.grid(row=0, column=3, sticky="ne", padx=(6, 0))

        # タブ: 「本日の表示」(毎日書き換え・年月指定なし・黒帯なし) / 「カレンダー」(年月指定)
        self._notebook = ttk.Notebook(self)
        self._notebook.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))
        for key in ("tab_today", "tab_calendar"):
            self._notebook.add(ttk.Frame(self._notebook, height=1), text=t(key))
        self._notebook.bind("<<NotebookTabChanged>>", lambda e: self._on_tab_changed())

        date_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        date_frame.grid(row=2, column=0, sticky="ew")

        self._tx(ttk.Label(date_frame), "year").grid(row=0, column=0)
        self._year_var = tk.IntVar(value=today.year)
        self._year_spin = ttk.Spinbox(
            date_frame, from_=YEAR_MIN, to=YEAR_MAX, textvariable=self._year_var, width=6,
            command=self._on_date_changed,
        )
        self._year_spin.grid(row=0, column=1, padx=(2, 15))
        self._year_spin.bind("<Return>", lambda e: self._on_date_changed())
        self._year_spin.bind("<FocusOut>", lambda e: self._on_date_changed())

        self._tx(ttk.Label(date_frame), "month").grid(row=0, column=2)
        self._month_var = tk.StringVar(value=MONTH_NAMES_EN[today.month - 1])
        self._month_combo = ttk.Combobox(
            date_frame, textvariable=self._month_var, values=MONTH_NAMES_EN,
            state="readonly", width=12,
        )
        self._month_combo.grid(row=0, column=3, padx=(2, 15))
        self._month_combo.bind("<<ComboboxSelected>>", lambda e: self._on_date_changed())

        options_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        options_frame.grid(row=3, column=0, sticky="ew")

        self._tx(ttk.Label(options_frame), "resolution").grid(row=0, column=0)
        self._resolution_var = tk.StringVar(value=DEFAULT_RESOLUTION_LABEL)
        self._resolution_combo = ttk.Combobox(
            options_frame, textvariable=self._resolution_var,
            values=[label for label, _, _ in RESOLUTION_PRESETS],
            state="readonly", width=20,
        )
        self._resolution_combo.grid(row=0, column=1, padx=(2, 15))
        self._resolution_combo.bind("<<ComboboxSelected>>", lambda e: self._on_date_changed())

        self._tx(ttk.Label(options_frame), "format").grid(row=0, column=2)
        self._format_var = tk.StringVar(value=DEFAULT_OUTPUT_FORMAT)
        for i, fmt in enumerate(OUTPUT_FORMATS):
            ttk.Radiobutton(
                options_frame, text=fmt, value=fmt, variable=self._format_var,
            ).grid(row=0, column=3 + i, padx=(2, 8))

        # 天気の場所: 一覧から選ぶか、地名を入力して検索(Enter)し候補から選ぶ
        self._weather_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        self._weather_frame.grid(row=4, column=0, sticky="ew")  # layout_frame とはタブで入れ替わる
        self._tx(ttk.Label(self._weather_frame), "weather_location").grid(row=0, column=0)
        self._weather_location_var = tk.StringVar(value=self._weather_location_text())
        self._weather_location_combo = ttk.Combobox(
            self._weather_frame, textvariable=self._weather_location_var,
            values=[t("weather_auto"), *WEATHER_LOCATION_PRESETS], width=30,
        )
        self._weather_location_combo.grid(row=0, column=1, padx=(2, 10))
        self._weather_location_combo.bind("<<ComboboxSelected>>", self._on_weather_location_selected)
        self._weather_location_combo.bind("<Return>", self._on_weather_location_search)
        self._tx(ttk.Button(
            self._weather_frame, command=self._on_weather_location_search,
        ), "weather_search").grid(row=0, column=2, padx=(0, 10))
        self._place_menu = tk.Menu(self, tearoff=False)
        self._weather_status_label = self._tx(
            ttk.Label(self._weather_frame),
            lambda: t(self._weather_status[0], **self._weather_status[1]))
        self._weather_status_label.grid(row=0, column=3, sticky="w")

        layout_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        layout_frame.grid(row=4, column=0, sticky="ew")

        self._tx(ttk.Label(layout_frame), "calendar_style").grid(row=0, column=0)
        calendar_layouts = [lo for lo in CALENDAR_LAYOUTS if lo != LAYOUT_TODAY]
        self._layout_var = tk.StringVar(value=calendar_layouts[0])  # カレンダータブの形式
        for i, layout in enumerate(calendar_layouts):
            self._tx(ttk.Radiobutton(
                layout_frame, value=layout,
                variable=self._layout_var, command=self._on_date_changed,
            ), "layout_" + layout).grid(row=0, column=1 + i, padx=(2, 8))

        overlay_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        overlay_frame.grid(row=5, column=0, sticky="ew")

        self._tx(ttk.Label(overlay_frame), "overlay").grid(row=0, column=0)
        self._overlay_alpha_var = tk.IntVar(value=OVERLAY_ALPHA_DEFAULT)
        self._overlay_scale = ttk.Scale(
            overlay_frame, from_=OVERLAY_ALPHA_MIN, to=OVERLAY_ALPHA_MAX,
            orient="horizontal", variable=self._overlay_alpha_var, length=200,
            command=self._on_overlay_scale_changed,
        )
        self._overlay_scale.grid(row=0, column=1, padx=(2, 8))

        self._overlay_value_label = ttk.Label(overlay_frame, text=self._overlay_percent_text())
        self._overlay_value_label.grid(row=0, column=2)

        # カレンダータブ専用の入力欄(本日の表示タブでは隠す)
        self._calendar_only_frames = [date_frame, layout_frame]
        overlay_frame.grid_remove()  # 黒帯は不要のため背景の濃さ欄は出さない(値は既定の0のまま)

        font_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        font_frame.grid(row=6, column=0, sticky="ew")

        self._tx(ttk.Label(font_frame), "font").grid(row=0, column=0)
        # 既定 Verdana → 無ければ近い順(DejaVu Sans / Segoe UI / Arial)→ 先頭
        default_family = next(
            (f for f in (DEFAULT_FONT_FAMILY, "DejaVu Sans", "Segoe UI", "Arial")
             if f in self._font_families),
            next(iter(self._font_families)),
        )
        self._font_family_var = tk.StringVar(value=default_family)
        self._font_family_combo = ttk.Combobox(
            font_frame, textvariable=self._font_family_var,
            values=sorted(self._font_families.keys()),
            state="readonly", width=20,
        )
        self._font_family_combo.grid(row=0, column=1, padx=(2, 15))
        self._font_family_combo.bind("<<ComboboxSelected>>", lambda e: self._on_date_changed())

        self._tx(ttk.Label(font_frame), "font_size").grid(row=0, column=2)
        self._font_size_var = tk.IntVar(value=CELL_FONT_SIZE_DEFAULT)
        self._font_size_scale = ttk.Scale(
            font_frame, from_=CELL_FONT_SIZE_MIN, to=CELL_FONT_SIZE_MAX,
            orient="horizontal", variable=self._font_size_var, length=160,
            command=self._on_font_size_scale_changed,
        )
        self._font_size_scale.grid(row=0, column=3, padx=(2, 8))

        self._font_size_value_label = ttk.Label(font_frame, text=str(self._font_size_var.get()))
        self._font_size_value_label.grid(row=0, column=4)

        self._stroke_enabled_var = tk.BooleanVar(value=STROKE_ENABLED_DEFAULT)
        self._stroke_checkbox = self._tx(ttk.Checkbutton(
            font_frame, variable=self._stroke_enabled_var,
            command=self._on_date_changed,
        ), "stroke")
        self._stroke_checkbox.grid(row=0, column=5, padx=(15, 0))

        # ttk.Label は width/height を文字数・行数単位でしか指定できず、画像未表示時に
        # 意図した16:9の箱にならない(正方形寄りになる)ため、ピクセル指定が正確な
        # tk.Canvas を使ってプレビュー領域のアスペクト比を保証する。
        self._preview_canvas = tk.Canvas(
            self, width=PREVIEW_MAX_WIDTH, height=PREVIEW_MAX_HEIGHT,
            background="#222222", highlightthickness=0,
        )
        self._preview_canvas.grid(row=7, column=0, padx=10, pady=10)
        self._preview_placeholder_text_id = self._preview_canvas.create_text(
            PREVIEW_MAX_WIDTH / 2, PREVIEW_MAX_HEIGHT / 2,
            text=t("preview_placeholder"), fill="#aaaaaa",
        )
        self._preview_image_id = None

        tray_frame = ttk.Frame(self, padding=(10, 0, 10, 10))
        tray_frame.grid(row=8, column=0, sticky="ew")
        tray_ok = tray_support.tray_available()
        self._tray_resident_var = tk.BooleanVar(
            value=bool(self._settings.get("tray_resident", False)) and tray_ok)
        self._tx(ttk.Checkbutton(
            tray_frame,
            variable=self._tray_resident_var, command=self._on_tray_option_changed,
            state="normal" if tray_ok else "disabled",
        ), lambda: t("tray_resident") + ("" if tray_ok else t("pystray_missing"))).grid(row=0, column=0, padx=(0, 20))
        autostart_ok = tray_support.autostart_supported()
        self._autostart_var = tk.BooleanVar(
            value=tray_support.is_autostart_enabled() if autostart_ok else False)
        self._tx(ttk.Checkbutton(
            tray_frame,
            variable=self._autostart_var, command=self._on_autostart_changed,
            state="normal" if autostart_ok else "disabled",
        ), "autostart").grid(row=0, column=1, padx=(0, 20))

        self._tx(ttk.Label(tray_frame), "language").grid(row=0, column=2)
        self._language_var = tk.StringVar(value=LANGUAGES[get_language()])
        language_combo = ttk.Combobox(
            tray_frame, textvariable=self._language_var, values=list(LANGUAGES.values()),
            state="readonly", width=10,
        )
        language_combo.grid(row=0, column=3, padx=(2, 0))
        language_combo.bind("<<ComboboxSelected>>", self._on_language_changed)

    def _overlay_percent_text(self) -> str:
        percent = round(self._overlay_alpha_var.get() / OVERLAY_ALPHA_MAX * 100)
        return f"{percent}%"

    def _on_overlay_scale_changed(self, _value):
        # ttk.Scale の値は浮動小数点で来るため整数へ丸める
        self._overlay_alpha_var.set(round(float(self._overlay_scale.get())))
        self._overlay_value_label.configure(text=self._overlay_percent_text())
        self._on_date_changed()

    def _on_font_size_scale_changed(self, _value):
        self._font_size_var.set(round(float(self._font_size_scale.get())))
        self._font_size_value_label.configure(text=str(self._font_size_var.get()))
        self._on_date_changed()

    def _on_select_image(self):
        path = filedialog.askopenfilename(
            title=t("dlg_choose_image"), filetypes=IMAGE_FILE_TYPES,
        )
        if not path:
            return
        self._source_image_path = path
        self._path_label.configure(text=path)
        # 自動更新(起動時・トレイ)でも同じ背景を使えるよう保存しておく
        self._settings["background_image"] = path
        tray_support.save_settings(self._settings)
        self._update_preview()

    def _is_today_tab(self) -> bool:
        return self._notebook.index(self._notebook.select()) == 0

    def _on_tab_changed(self):
        for frame in self._calendar_only_frames:
            if self._is_today_tab():
                frame.grid_remove()
            else:
                frame.grid()
        if self._is_today_tab():
            self._weather_frame.grid()
        else:
            self._weather_frame.grid_remove()
        self._update_preview()

    def _on_date_changed(self):
        self._update_preview()

    def _get_selected_year_month(self) -> tuple[int, int]:
        year = int(self._year_var.get())
        month = MONTH_NAMES_EN.index(self._month_var.get()) + 1
        return year, month

    def _get_selected_resolution(self) -> tuple[int, int]:
        return RESOLUTION_LABEL_TO_SIZE[self._resolution_var.get()]

    def _get_preview_render_size(self) -> tuple[int, int]:
        """プレビュー描画サイズを、選択中の出力解像度と同じ縦横比で算出する。

        高さは基準解像度(CELL_FONT_SIZE_REFERENCE_HEIGHT)に固定し、フォントサイズの
        丸め誤差を避けつつ、幅だけを選択解像度のアスペクト比に合わせて調整する。
        """
        target_width, target_height = self._get_selected_resolution()
        aspect_ratio = target_width / target_height
        preview_height = CELL_FONT_SIZE_REFERENCE_HEIGHT
        preview_width = round(preview_height * aspect_ratio)
        return preview_width, preview_height

    def _render(self, target_width: int, target_height: int, force_today: bool = False) -> Image.Image:
        if self._source_image_path:
            source = load_image(self._source_image_path)
        else:
            source = _get_default_background()
        fitted = fit_to_16_9(source, target_width, target_height)
        year, month = self._get_selected_year_month()
        overlay_alpha = int(self._overlay_alpha_var.get())
        layout = LAYOUT_TODAY if (force_today or self._is_today_tab()) else self._layout_var.get()
        highlight_date = None
        weather_data = None
        if layout == LAYOUT_TODAY:
            # 「本日の表示」は常に今日の日付(年月の選択は無視)
            today = datetime.date.today()
            year, month = today.year, today.month
            highlight_date = (today.year, today.month, today.day)
            weather_data = self._weather_data
            overlay_alpha = 0  # 本日の表示は黒帯なし
        font_paths = self._font_families[self._font_family_var.get()]
        cell_font_size = int(self._font_size_var.get())
        stroke_enabled = bool(self._stroke_enabled_var.get())
        return draw_calendar(
            fitted, year, month, overlay_alpha, layout,
            font_regular_path=font_paths["regular"],
            font_bold_path=font_paths["bold"],
            cell_font_size=cell_font_size,
            stroke_enabled=stroke_enabled,
            highlight_date=highlight_date,
            weather_data=weather_data,
        )

    def _update_preview(self):
        try:
            # プレビューは基準解像度の高さでレンダリングしてから表示用に縮小する。
            # 幅は選択中の出力解像度と同じアスペクト比に合わせる。
            # (プレビュー解像度をそのまま小さくして直接描画すると、フォントサイズが
            # 整数pxに丸められる際にスライダーの小さな変化が消えてしまう
            # 「見た目が変わらないように見えるバグ」が起きるため、高さは基準解像度を維持する)
            preview_width, preview_height = self._get_preview_render_size()
            rendered_full = self._render(preview_width, preview_height)
            rendered_preview = rendered_full.copy()
            rendered_preview.thumbnail((PREVIEW_MAX_WIDTH, PREVIEW_MAX_HEIGHT), Image.LANCZOS)
        except ImageLoadError as exc:
            logger.error("画像読み込みエラー: %s", exc)
            messagebox.showerror(t("err_image"), str(exc))
            return
        except InvalidCalendarDateError as exc:
            logger.error("日付エラー: %s", exc)
            messagebox.showerror(t("err_date"), str(exc))
            return
        except Exception:
            logger.exception("プレビュー生成中に予期しないエラーが発生しました。")
            messagebox.showerror(t("err_title"), t("err_preview"))
            return

        self._preview_photo = ImageTk.PhotoImage(rendered_preview)
        self._preview_canvas.delete(self._preview_placeholder_text_id)
        # アスペクト比を保ったまま縮小しているため、余白ができる方向をキャンバス中央に配置する
        offset_x = (PREVIEW_MAX_WIDTH - rendered_preview.width) // 2
        offset_y = (PREVIEW_MAX_HEIGHT - rendered_preview.height) // 2
        if self._preview_image_id is None:
            self._preview_image_id = self._preview_canvas.create_image(
                offset_x, offset_y, anchor="nw", image=self._preview_photo,
            )
        else:
            self._preview_canvas.coords(self._preview_image_id, offset_x, offset_y)
            self._preview_canvas.itemconfigure(self._preview_image_id, image=self._preview_photo)
        self._save_button.configure(state="normal")

    def _on_save(self):
        fmt = self._format_var.get()
        extension = FORMAT_EXTENSIONS[fmt]
        save_path = filedialog.asksaveasfilename(
            title=t("dlg_save_to"),
            defaultextension=extension,
            filetypes=FORMAT_FILE_TYPES[fmt],
        )
        if not save_path:
            return

        try:
            target_width, target_height = self._get_selected_resolution()
            # 保存時は選択された解像度でフル解像度レンダリングする
            final_image = self._render(target_width, target_height)
            save_kwargs = {"quality": JPEG_SAVE_QUALITY} if fmt == FORMAT_JPEG else {}
            final_image.save(save_path, format=fmt, **save_kwargs)
        except (ImageLoadError, InvalidCalendarDateError) as exc:
            logger.error("保存用画像の生成に失敗しました: %s", exc)
            messagebox.showerror(t("err_title"), str(exc))
            return
        except Exception:
            logger.exception("画像の保存に失敗しました: %s", save_path)
            messagebox.showerror(t("err_save_title"), t("err_save"))
            return
        messagebox.showinfo(t("saved_title"), t("saved", path=save_path))


def _set_app_user_model_id() -> None:
    """Windows: タスクバーのアイコンを pythonw ではなくこのアプリのものにする(Tk 生成前に呼ぶ)。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CalendarWallpaperMaker.gui")
    except (AttributeError, OSError) as exc:
        logger.warning("AppUserModelID を設定できない: %s", exc)


def _apply_window_icon(root: tk.Tk) -> None:
    assets = tray_support.resource_path("assets")
    ico = os.path.join(assets, "app_icon.ico")
    png = os.path.join(assets, "app_icon.png")
    if sys.platform == "win32" and os.path.isfile(ico):
        try:
            root.iconbitmap(default=ico)
            return
        except tk.TclError as exc:
            logger.warning("アイコン(.ico)を設定できない: %s", exc)
    if os.path.isfile(png):
        try:
            root._app_icon = tk.PhotoImage(file=png)  # GC 対策で保持
            root.iconphoto(True, root._app_icon)
        except tk.TclError as exc:
            logger.warning("アイコン(.png)を設定できない: %s", exc)


def main():
    logger.info("起動: v%s", APP_VERSION)
    _set_app_user_model_id()
    # 二重起動の防止: すでに起動中なら、そちらのウィンドウを前面に出して終了する
    show_requests: queue.Queue = queue.Queue()
    instance_lock = tray_support.acquire_single_instance(lambda: show_requests.put("open"))
    if instance_lock is None:
        logger.info("すでに起動しています。既存のウィンドウを開きます。")
        return
    # 「開く」要求はトレイのイベントと同じキューで処理する
    app = CalendarWallpaperApp(start_in_tray="--tray" in sys.argv[1:], event_queue=show_requests)
    app.mainloop()


if __name__ == "__main__":
    main()
