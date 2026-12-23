"""天気の取り直し・日付変更時の更新のテスト。実行: python -m unittest discover tests"""

import datetime
import os
import queue
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app

GOOD = {"emoji": "☀️", "high_temp": 9, "low_temp": 1, "precipitation_prob": None}
FAILED = dict.fromkeys(GOOD)
NOW = datetime.datetime(2026, 12, 23, 8, 0)
TODAY = NOW.date()
YESTERDAY = TODAY - datetime.timedelta(days=1)


class FakeDateTime(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


class FakeDate(datetime.date):
    @classmethod
    def today(cls):
        return TODAY


class RefreshTest(unittest.TestCase):
    def setUp(self):
        for name, fake in (("datetime", FakeDateTime), ("date", FakeDate)):
            patcher = mock.patch.object(app.datetime, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        a = self.app = app.CalendarWallpaperApp.__new__(app.CalendarWallpaperApp)
        a._weather_location = "岡山"
        a._weather_location_label, a._place_query, a._settings = "", None, {}
        a._weather_location_var = mock.Mock()
        a._weather_status = ("weather_loading", {})
        a._weather_status_label = mock.Mock()
        a._weather_data, a._weather_fetched_at = GOOD, NOW
        a._refresh_running = a._refresh_apply = False
        a._last_refresh_at = None
        a._last_applied_date, a._last_applied_is_today_layout = TODAY, True
        a._tray_icon = object()
        a._tray_events = queue.Queue()
        a.after = mock.Mock()
        a._apply_today_wallpaper = mock.Mock()
        a._update_preview = mock.Mock()

    def check(self):
        with mock.patch.object(self.app, "_start_refresh") as start:
            self.app._check_date_changed()
        self.app.after.assert_called_once()
        return start

    def test_failure_keeps_todays_weather(self):
        for data in (FAILED, {}, None):
            self.app._on_weather_fetched(data, "岡山")
            self.assertEqual(self.app._weather_data, GOOD)

    def test_failure_drops_yesterdays_weather(self):
        self.app._weather_fetched_at = NOW - datetime.timedelta(days=1)
        self.app._refresh_apply = True
        self.app._on_weather_fetched(FAILED, "岡山")
        self.assertIsNone(self.app._weather_data)
        self.app._apply_today_wallpaper.assert_called_once()

    def test_late_success_reapplies_today_layout_only(self):
        self.app._on_weather_fetched(GOOD, "岡山")
        self.app._apply_today_wallpaper.assert_called_once()
        self.app._apply_today_wallpaper.reset_mock()
        self.app._last_applied_is_today_layout = False
        self.app._on_weather_fetched(GOOD, "岡山")
        self.app._apply_today_wallpaper.assert_not_called()

    def test_no_refresh_when_up_to_date(self):
        self.check().assert_not_called()

    def test_date_change_refreshes_immediately(self):
        self.app._last_applied_date = YESTERDAY
        self.app._last_refresh_at = datetime.datetime(2026, 12, 22, 23, 59)
        self.check().assert_called_once_with(apply=True)

    def test_missing_weather_retries_after_interval(self):
        self.app._weather_fetched_at = None
        self.app._last_refresh_at = NOW - datetime.timedelta(minutes=4)
        self.check().assert_not_called()
        self.app.after.reset_mock()
        self.app._last_refresh_at = NOW - datetime.timedelta(minutes=5)
        self.check().assert_called_once_with(apply=False)

    def test_weather_is_refreshed_every_interval(self):
        self.app._weather_fetched_at = NOW - app.WEATHER_REFRESH_INTERVAL + datetime.timedelta(minutes=1)
        self.check().assert_not_called()
        self.app.after.reset_mock()
        self.app._weather_fetched_at = NOW - app.WEATHER_REFRESH_INTERVAL
        self.check().assert_called_once_with(apply=False)

    def test_apply_request_during_fetch_is_not_lost(self):
        self.app._refresh_running = True
        self.app._start_refresh(apply=True)
        self.app._on_weather_fetched(FAILED, "岡山")
        self.app._apply_today_wallpaper.assert_called_once()
        self.assertFalse(self.app._refresh_running)

    def test_result_for_previous_location_is_discarded(self):
        self.app._refresh_running = self.app._refresh_apply = True
        self.app._weather_data = None
        with mock.patch.object(self.app, "_start_refresh") as start:
            self.app._on_weather_fetched(GOOD, "東京")
        start.assert_called_once_with(apply=False)
        self.assertIsNone(self.app._weather_data)
        self.assertTrue(self.app._refresh_apply)  # 適用の要求は次の取得へ引き継ぐ

    def enter(self, text, method="_on_weather_location_search"):
        """地名欄に text を入れて操作し、(_start_refresh, 検索関数) のモックを返す。"""
        self.app._weather_location_var = mock.Mock(get=lambda: text)
        with mock.patch.object(self.app, "_start_refresh") as start, \
                mock.patch.object(app, "search_places", return_value=[]) as search, \
                mock.patch.object(app.tray_support, "save_settings"):
            getattr(self.app, method)()
            if self.app._place_query is not None:
                event = self.app._tray_events.get(timeout=5)
                self.assertEqual(event, ("places", self.app._place_query, []))
                self.app._on_places_found(*event[1:])
        return start, search

    def test_selected_location_is_saved_and_refetched(self):
        for text, expected in (("倉敷", "倉敷"), (app.t("weather_auto"), "")):
            with self.subTest(text=text):
                self.app._weather_data = GOOD
                self.enter(text, "_on_weather_location_selected")[0].assert_called_once()
                self.assertEqual(self.app._settings["weather_location"], expected)
                self.assertIsNone(self.app._weather_data)

    def test_search_without_result_uses_typed_name(self):
        for text, expected in (("  서울 ", "서울"), ("x" * 500, "x" * 100)):
            with self.subTest(text=text[:10]):
                start, search = self.enter(text)
                search.assert_called_once_with(expected, app.get_language())
                start.assert_called_once()
                self.assertEqual(self.app._settings["weather_location"], expected)

    def test_blank_or_same_location_is_ignored(self):
        for text in ("", "   ", "岡山"):
            start, search = self.enter(text)
            start.assert_not_called()
            search.assert_not_called()
            self.assertEqual((self.app._weather_location, self.app._weather_data), ("岡山", GOOD))

    def test_stale_search_result_is_ignored(self):
        self.app._place_query = "Paris"
        self.app._on_places_found("London", [("London, UK", "51.51,-0.13")])
        self.assertEqual((self.app._place_query, self.app._weather_location), ("Paris", "岡山"))

    def test_auto_prefers_device_location_then_ip(self):
        self.app._weather_location = ""
        for device, target, key in (("34.66,133.93", "34.66,133.93", "weather_place_device"),
                                    (None, "", "weather_place_ip")):
            with self.subTest(device=device), \
                    mock.patch.object(app, "get_device_coordinates", return_value=device), \
                    mock.patch.object(app, "fetch_weather_detailed", return_value=GOOD) as fetch:
                self.app._refresh_running = False
                self.app._start_refresh(apply=False)
                self.assertEqual(self.app._tray_events.get(timeout=5), ("weather", GOOD, "", key))
                fetch.assert_called_once_with(location=target)

    def test_fetch_exception_still_reports_completion(self):
        with mock.patch.object(app, "fetch_weather_detailed", side_effect=RuntimeError), \
                self.assertLogs(app.logger, "ERROR"):
            self.app._start_refresh(apply=False)
            self.assertEqual(self.app._tray_events.get(timeout=5), ("weather", None, "岡山", "weather_place"))


if __name__ == "__main__":
    unittest.main()
