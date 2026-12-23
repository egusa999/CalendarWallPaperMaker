"""天気取得(wttr.in)のテスト。通信はしない。実行: python -m unittest discover tests"""

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import weather

RESPONSE = {
    "current_condition": [{"weatherDesc": [{"value": "Sunny"}]}],
    "nearest_area": [{"areaName": [{"value": "Kurashiki"}], "region": [{"value": "Oka\x8dyama"}]}],
    "weather": [{"maxtempC": "11", "mintempC": "-5", "hourly": [{"chanceofrain": "20"}]}],
}


class WeatherTest(unittest.TestCase):
    def fetch(self, location, response):
        result = SimpleNamespace(returncode=0, stdout=json.dumps(response))
        with mock.patch.object(weather, "_fetch_url", return_value=result) as get:
            return weather.fetch_weather_detailed(location=location), get.call_args[0][0]

    def test_location_is_url_encoded(self):
        for location, path in (("倉敷", "%E5%80%89%E6%95%B7"), ("", ""), ("a/b?c#d", "a%2Fb%3Fc%23d")):
            with self.subTest(location=location):
                self.assertEqual(self.fetch(location, RESPONSE)[1], f"https://wttr.in/{path}?format=j1")

    def test_place_and_temperatures(self):
        data, _ = self.fetch("倉敷", RESPONSE)
        self.assertEqual((data["place"], data["high_temp"], data["low_temp"], data["precipitation_prob"]),
                         ("Kurashiki, Okayama", 11, -5, 20))

    def test_missing_place_does_not_break_weather(self):
        for area in ([], None, [{"areaName": []}]):
            data, _ = self.fetch("倉敷", {**RESPONSE, "nearest_area": area})
            self.assertIsNone(data["place"])
            self.assertEqual(data["high_temp"], 11)


if __name__ == "__main__":
    unittest.main()
