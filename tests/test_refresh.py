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
            self.app._on_weather_fetched(data)
            self.assertEqual(self.app._weather_data, GOOD)

    def test_failure_drops_yesterdays_weather(self):
        self.app._weather_fetched_at = NOW - datetime.timedelta(days=1)
        self.app._refresh_apply = True
        self.app._on_weather_fetched(FAILED)
        self.assertIsNone(self.app._weather_data)
        self.app._apply_today_wallpaper.assert_called_once()

    def test_late_success_reapplies_today_layout_only(self):
        self.app._on_weather_fetched(GOOD)
        self.app._apply_today_wallpaper.assert_called_once()
        self.app._apply_today_wallpaper.reset_mock()
        self.app._last_applied_is_today_layout = False
        self.app._on_weather_fetched(GOOD)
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
        self.app._on_weather_fetched(FAILED)
        self.app._apply_today_wallpaper.assert_called_once()
        self.assertFalse(self.app._refresh_running)

    def test_fetch_exception_still_reports_completion(self):
        with mock.patch.object(app, "fetch_weather_detailed", side_effect=RuntimeError), \
                self.assertLogs(app.logger, "ERROR"):
            self.app._start_refresh(apply=False)
            self.assertEqual(self.app._tray_events.get(timeout=5), ("weather", None))


if __name__ == "__main__":
    unittest.main()
