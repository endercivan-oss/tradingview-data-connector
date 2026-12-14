"""Command line: ``python -m tradingview_connector EURUSD --exchange OANDA -t 1h -n 500 -o out.csv``"""

import argparse
import sys

from .connector import TradingViewConnector, TradingViewError
from .auth import AuthenticationError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Export TradingView OHLCV data")
    parser.add_argument("symbol", help="Symbol, e.g. EURUSD or NASDAQ:AAPL")
    parser.add_argument("-e", "--exchange", help="Exchange prefix, e.g. OANDA, BINANCE")
    parser.add_argument("-t", "--timeframe", default="1D", help="1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M (default 1D)")
    parser.add_argument("-n", "--limit", type=int, default=100, help="Number of bars, max 5000 (default 100)")
    parser.add_argument("-o", "--output", help="Output file (.csv or .json). Prints to stdout if omitted")
    parser.add_argument("--extended", action="store_true", help="Include extended-hours bars")
    parser.add_argument("--offline", action="store_true", help="Use generated sample data, no network")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    connector = TradingViewConnector(offline=args.offline)
    kwargs = {"exchange": args.exchange, "extended_session": args.extended}
    try:
        if args.output and args.output.lower().endswith(".json"):
            path = connector.export_to_json(args.symbol, args.timeframe, args.limit, args.output, **kwargs)
        elif args.output:
            path = connector.export_to_csv(args.symbol, args.timeframe, args.limit, args.output, **kwargs)
        else:
            df = connector.get_chart_data(args.symbol, args.timeframe, args.limit, **kwargs)
            print(df.to_string(index=False))
            return 0
    except (TradingViewError, AuthenticationError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
