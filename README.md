# TradingView Data Connector

Fetch OHLCV chart data from TradingView into pandas, CSV or JSON.

TradingView has no official public data API. This connector speaks the same
WebSocket protocol TradingView's own web charts use
(`wss://data.tradingview.com`). That protocol is unofficial and can change
without notice, so check that your use fits TradingView's terms of service.

## Install

```bash
pip install -r requirements.txt
```

## Python

```python
from tradingview_connector import TradingViewConnector

tv = TradingViewConnector()          # anonymous; see "Login" below
df = tv.get_chart_data("EURUSD", exchange="OANDA", timeframe="1h", limit=500)
tv.export_to_csv("NASDAQ:AAPL", "1D", 1000, "aapl.csv")
```

`df` has the columns `timestamp` (UTC), `open`, `high`, `low`, `close` and `volume`, oldest bar first.

- **Timeframes:** `1m 3m 5m 15m 30m 45m 1h 2h 3h 4h 1D 1W 1M` (`3mo` = 3 months)
- **Limit:** 1–5000 bars per request
- **Options:** `exchange=`, `adjustment="splits"|"dividends"`, `extended_session=True`
- `offline=True` returns generated sample data and makes no network calls

## Command line

```bash
python -m tradingview_connector EURUSD --exchange OANDA -t 4h -n 1000 -o eurusd_4h.csv
```

## Login

Anonymous sessions work for most symbols but can be delayed. To use your
account's data, copy `.env.example` to `.env` and set either
`TRADINGVIEW_USERNAME`/`TRADINGVIEW_PASSWORD`, or `TRADINGVIEW_AUTH_TOKEN`.
Accounts with 2FA need the token option.

## Tests

```bash
python -m unittest discover -s tests
```

The tests replay scripted server messages, so they need no network.
