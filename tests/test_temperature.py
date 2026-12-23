"""気温表示のテスト。実行: python -m unittest discover tests"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from calendar_renderer import format_temperature_range


class TemperatureFormatTest(unittest.TestCase):
    def test_only_negative_values_have_sign(self):
        for high, low, expected in (
            (9, 1, "9/1°C"), (4, -2, "4/-2°C"), (-1, -5, "-1/-5°C"), (0, 0, "0/0°C"),
        ):
            with self.subTest(high=high, low=low):
                self.assertEqual(format_temperature_range(high, low), expected)


if __name__ == "__main__":
    unittest.main()
