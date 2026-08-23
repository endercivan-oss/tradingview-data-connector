"""Example: Export TradingView chart data"""

import sys
sys.path.insert(0, "..")

from tradingview_connector import TradingViewConnector


def main():
    """Main example function"""
    # Initialize connector
    connector = TradingViewConnector()

    # Example 1: Fetch chart data
    print("=" * 50)
    print("Example 1: Fetch Chart Data")
    print("=" * 50)
    data = connector.get_chart_data(symbol="EURUSD", timeframe="1D", limit=50)
    print("\nData preview:")
    print(data.head())
    print(f"\nTotal candles: {len(data)}")

    # Example 2: Export to CSV
    print("\n" + "=" * 50)
    print("Example 2: Export to CSV")
    print("=" * 50)
    csv_file = connector.export_to_csv(
        symbol="EURUSD", timeframe="1D", limit=100, filename="eurusd_data.csv"
    )

    # Example 3: Export to JSON
    print("\n" + "=" * 50)
    print("Example 3: Export to JSON")
    print("=" * 50)
    json_file = connector.export_to_json(
        symbol="EURUSD", timeframe="1h", limit=50, filename="eurusd_data.json"
    )

    connector.close()
    print("\n✅ All exports completed!")


if __name__ == "__main__":
    main()
