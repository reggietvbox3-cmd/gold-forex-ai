import unittest
from scanner_core import ema, rsi, aggregate, analyse

class ScannerTests(unittest.TestCase):
    def test_ema_length(self):
        values = [1.0, 2.0, 3.0, 4.0]
        self.assertEqual(len(ema(values, 3)), 4)

    def test_rsi_flat_market(self):
        self.assertEqual(rsi([5.0] * 20), 100.0)

    def test_aggregate_excludes_forming_bar(self):
        rows = [{"time": 0, "open": 1, "high": 2, "low": 0.5, "close": 1.5},
                {"time": 60, "open": 1.5, "high": 2, "low": 1, "close": 1.8},
                {"time": 300, "open": 1.8, "high": 2.1, "low": 1.7, "close": 2}]
        bars = aggregate(rows, 300)
        self.assertEqual(len(bars), 1)

if __name__ == "__main__":
    unittest.main()
