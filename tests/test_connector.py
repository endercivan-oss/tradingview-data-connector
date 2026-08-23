"""Tests for TradingView connector"""

import unittest
import sys
sys.path.insert(0, "..")

from tradingview_connector import TradingViewConnector


class TestTradingViewConnector(unittest.TestCase):
    """Test cases for TradingViewConnector"""

    def setUp(self):
        """Set up test fixtures"""
        self.connector = TradingViewConnector()

    def test_get_chart_data(self):
        """Test fetching chart data"""
        data = self.connector.get_chart_data("EURUSD", "1D", 50)
        self.assertIsNotNone(data)
        self.assertEqual(len(data), 50)
        self.assertIn("open", data.columns)
        self.assertIn("close", data.columns)

    def test_export_to_csv(self):
        """Test CSV export"""
        filename = self.connector.export_to_csv("EURUSD", "1D", 10, "test.csv")
        self.assertIsNotNone(filename)

    def tearDown(self):
        """Clean up after tests"""
        self.connector.close()


if __name__ == "__main__":
    unittest.main()
