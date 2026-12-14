"""Main TradingView connector class."""

import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from . import protocol
from .auth import TradingViewAuth
from .utils import MAX_BARS, normalize_symbol, to_tv_interval, validate_symbol

WS_URL = "wss://data.tradingview.com/socket.io/websocket"
WS_HEADERS = ["Origin: https://data.tradingview.com"]
COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

# Server messages that mean the request failed.
_ERROR_METHODS = {"symbol_error", "series_error", "critical_error", "protocol_error"}


class TradingViewError(RuntimeError):
    """Raised when TradingView rejects a request or the stream ends unexpectedly."""


def _default_ws_factory(url: str, header: List[str], timeout: float):
    import websocket  # websocket-client

    return websocket.create_connection(url, header=header, timeout=timeout)


class TradingViewConnector:
    """Fetch and export OHLCV chart data from TradingView.

    Args:
        username / password / auth_token: optional credentials, see
            :class:`TradingViewAuth`. Without them data is fetched anonymously.
        timeout: seconds to wait for the server before giving up.
        offline: return generated sample data instead of connecting. Useful for
            demos and tests without network access.
        ws_factory: callable ``(url, header, timeout) -> connection`` used to
            open the WebSocket; the connection needs ``send``, ``recv`` and
            ``close``. Override for testing or proxies.
    """

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        auth_token: Optional[str] = None,
        timeout: float = 20.0,
        offline: bool = False,
        ws_factory: Optional[Callable[..., Any]] = None,
        auth: Optional[TradingViewAuth] = None,
    ):
        self.auth = auth or TradingViewAuth(username, password, auth_token)
        self.timeout = timeout
        self.offline = offline
        self._ws_factory = ws_factory or _default_ws_factory

    # ------------------------------------------------------------------ fetch

    def get_chart_data(
        self,
        symbol: str,
        timeframe: str = "1D",
        limit: int = 100,
        exchange: Optional[str] = None,
        adjustment: str = "splits",
        extended_session: bool = False,
    ) -> pd.DataFrame:
        """Fetch the most recent ``limit`` bars for a symbol.

        Args:
            symbol: e.g. ``'EURUSD'``, ``'AAPL'`` or ``'NASDAQ:AAPL'``.
            timeframe: ``'1m'``, ``'5m'``, ``'1h'``, ``'4h'``, ``'1D'``, ``'1W'``, ``'1M'``...
            limit: number of bars, 1 to 5000.
            exchange: exchange prefix if ``symbol`` has none (e.g. ``'OANDA'``).
            adjustment: ``'splits'`` or ``'dividends'``.
            extended_session: include pre/post-market bars for equities.

        Returns:
            DataFrame with columns timestamp (UTC), open, high, low, close, volume,
            sorted oldest first.
        """
        full_symbol = normalize_symbol(symbol, exchange)
        if not validate_symbol(full_symbol):
            raise ValueError(f"Invalid symbol: {symbol!r}")
        if not 1 <= int(limit) <= MAX_BARS:
            raise ValueError(f"limit must be between 1 and {MAX_BARS}, got {limit}")
        interval = to_tv_interval(timeframe)

        if self.offline:
            return self._create_sample_data(int(limit), timeframe)

        session = "extended" if extended_session else "regular"
        bars = self._fetch_bars(full_symbol, interval, int(limit), adjustment, session)
        return self._bars_to_frame(bars)

    def _fetch_bars(
        self, symbol: str, interval: str, limit: int, adjustment: str, session: str
    ) -> List[tuple]:
        try:
            ws = self._ws_factory(WS_URL, WS_HEADERS, self.timeout)
        except Exception as exc:
            raise TradingViewError(f"Could not connect to TradingView: {exc}") from exc
        try:
            chart_session = protocol.generate_session_id("cs")
            for method, params in [
                ("set_auth_token", [self.auth.get_token()]),
                ("chart_create_session", [chart_session, ""]),
                ("resolve_symbol", [chart_session, "symbol_1",
                                    protocol.symbol_spec(symbol, adjustment, session)]),
                ("create_series", [chart_session, "s1", "s1", "symbol_1", interval, limit]),
            ]:
                ws.send(protocol.encode_message(method, params))
            return self._read_until_complete(ws, symbol)
        finally:
            try:
                ws.close()
            except Exception:
                pass

    def _read_until_complete(self, ws, symbol: str) -> List[tuple]:
        bars: Dict[float, tuple] = {}
        deadline = time.monotonic() + self.timeout
        while True:
            if time.monotonic() > deadline:
                raise TradingViewError(f"Timed out waiting for {symbol} data")
            raw = ws.recv()
            if not raw:
                raise TradingViewError("Connection closed before data was complete")
            for payload in protocol.split_frames(raw):
                if protocol.is_heartbeat(payload):
                    ws.send(protocol.frame(payload))  # echo keeps the session alive
                    continue
                msg = protocol.decode_payload(payload)
                if msg is None:
                    continue  # session-info hello and other non-call payloads
                method = msg.get("m")
                if method in _ERROR_METHODS:
                    raise TradingViewError(f"{method} for {symbol}: {msg.get('p')}")
                for bar in protocol.extract_bars(msg):
                    bars[bar[0]] = bar  # later updates to the same bar win
                if method == "series_completed":
                    return [bars[k] for k in sorted(bars)]

    @staticmethod
    def _bars_to_frame(bars: List[tuple]) -> pd.DataFrame:
        df = pd.DataFrame(bars, columns=COLUMNS)
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
        return df

    # ----------------------------------------------------------------- export

    def export_to_csv(
        self,
        symbol: str,
        timeframe: str = "1D",
        limit: int = 100,
        filename: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Fetch data and write it to CSV. Returns the file path."""
        df = self.get_chart_data(symbol, timeframe, limit, **kwargs)
        filename = filename or self._default_filename(symbol, timeframe, "csv")
        df.to_csv(filename, index=False)
        return filename

    def export_to_json(
        self,
        symbol: str,
        timeframe: str = "1D",
        limit: int = 100,
        filename: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Fetch data and write it to JSON (list of records, ISO dates). Returns the file path."""
        df = self.get_chart_data(symbol, timeframe, limit, **kwargs)
        filename = filename or self._default_filename(symbol, timeframe, "json")
        df.to_json(filename, orient="records", indent=2, date_format="iso")
        return filename

    @staticmethod
    def _default_filename(symbol: str, timeframe: str, ext: str) -> str:
        safe = symbol.replace(":", "_").replace("/", "_")
        return f"{safe}_{timeframe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"

    # ------------------------------------------------------------ sample data

    @staticmethod
    def _create_sample_data(limit: int, timeframe: str = "1D", seed: int = 42) -> pd.DataFrame:
        """Generate a plausible random-walk OHLCV series (high >= open/close >= low)."""
        from .utils import parse_timeframe

        value, unit = parse_timeframe(timeframe)
        freq = {"m": "min", "h": "h", "d": "D", "w": "W", "mo": "MS"}[unit]
        rng = np.random.default_rng(seed)
        end = pd.Timestamp(datetime.now(timezone.utc)).floor("min")
        dates = pd.date_range(end=end, periods=limit, freq=f"{value}{freq}")

        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, limit)))
        open_ = np.concatenate([[close[0]], close[:-1]])
        spread = np.abs(rng.normal(0, 0.005, limit)) * close
        return pd.DataFrame({
            "timestamp": dates,
            "open": open_,
            "high": np.maximum(open_, close) + spread,
            "low": np.minimum(open_, close) - spread,
            "close": close,
            "volume": rng.uniform(1e6, 5e6, limit),
        })

    def close(self) -> None:
        """Kept for backwards compatibility; each fetch opens and closes its own socket."""

    def __enter__(self) -> "TradingViewConnector":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
