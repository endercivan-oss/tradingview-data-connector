"""Example: fetch and export TradingView chart data.

Run from the repo root:  python examples/export_data.py [--offline]
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tradingview_connector import TradingViewConnector  # noqa: E402


def main():
    offline = "--offline" in sys.argv
    with TradingViewConnector(offline=offline) as tv:
        df = tv.get_chart_data("EURUSD", exchange="OANDA", timeframe="1h", limit=50)
        print(df.tail())
        print(f"\n{len(df)} bars")

        print(tv.export_to_csv("EURUSD", "1D", 500, "eurusd_daily.csv", exchange="OANDA"))
        print(tv.export_to_json("BTCUSDT", "4h", 200, "btcusdt_4h.json", exchange="BINANCE"))


if __name__ == "__main__":
    main()
