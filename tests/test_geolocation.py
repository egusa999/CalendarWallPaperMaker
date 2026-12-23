"""位置情報・地名検索のテスト。通信はしない。実行: python -m unittest discover tests"""

import io
import json
import os
import subprocess
import sys
import unittest
import urllib.parse
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import geolocation as geo


def place(name, lat, lon, admin1=None, country="日本"):
    return {"name": name, "admin1": admin1, "country": country, "latitude": lat, "longitude": lon}


class GeolocationTest(unittest.TestCase):
    def setUp(self):
        geo.logger.disabled = True
        self.addCleanup(setattr, geo.logger, "disabled", False)

    def test_format_coordinates(self):
        for args, expected in (((34.6617, 133.935), "34.66,133.94"), ((-33.87, "151.21"), "-33.87,151.21"),
                               ((91, 0), None), ((0, 181), None), ((None, 1), None), (("nan", 1), None)):
            with self.subTest(args=args):
                self.assertEqual(geo.format_coordinates(*args), expected)

    def search(self, name, answers):
        """answers: 検索語 → results。検索語の順番も返す。"""
        asked = []

        def urlopen(url, timeout):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["name"][0]
            asked.append(query)
            answer = answers.get(query, {})
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(json.dumps(answer).encode())
        with mock.patch.object(geo.urllib.request, "urlopen", urlopen):
            return geo.search_places(name), asked

    def test_kanji_city_is_searched_with_suffix_first(self):
        found, asked = self.search("岡山", {
            "岡山市": {"results": [place("岡山市", 34.65, 133.93, "岡山県")]},
            "岡山": {"results": [place("岡山", 34.75, 135.64, "大阪府"), place("重複", 34.65, 133.93)]},
        })
        self.assertEqual(asked, ["岡山市", "岡山"])
        self.assertEqual(found, [("岡山市, 岡山県, 日本", "34.65,133.93"), ("岡山, 大阪府, 日本", "34.75,135.64")])

    def test_other_names_are_searched_as_is(self):
        for name in ("Paris", "パリ", "倉敷市"):
            self.assertEqual(self.search(name, {})[1], [name])
        self.assertEqual(self.search("  ", {}), ([], []))

    def test_broken_answers_give_no_places(self):
        for answer in (OSError("offline"), [], {"results": None}, {"results": [None, {}, place("", 1, 1, country="")]}):
            with self.subTest(answer=answer):
                self.assertEqual(self.search("Paris", {"Paris": answer})[0], [])

    def test_device_location(self):
        for outcome, expected in (("34.6617,133.9350\r\n", "34.66,133.94"), ("", None), ("error", None),
                                  ("99.0,1.0", None), (OSError("missing"), None),
                                  (subprocess.TimeoutExpired("powershell", 1), None)):
            run = mock.Mock(side_effect=outcome) if isinstance(outcome, Exception) else mock.Mock(
                return_value=SimpleNamespace(stdout=outcome, returncode=0))
            with self.subTest(outcome=outcome), mock.patch.object(geo.sys, "platform", "win32"), \
                    mock.patch.object(geo.subprocess, "run", run):
                self.assertEqual(geo.get_device_coordinates(), expected)

    def test_device_location_is_windows_only(self):
        with mock.patch.object(geo.sys, "platform", "linux"), mock.patch.object(geo.subprocess, "run") as run:
            self.assertIsNone(geo.get_device_coordinates())
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
