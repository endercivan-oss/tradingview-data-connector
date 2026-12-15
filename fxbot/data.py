"""Download fresh candles from Twelve Data (free API key: https://twelvedata.com)."""

import os
from typing import Optional

import pandas as pd
import requests

API_URL = "https://api.twelvedata.com/time_series"
INTERVALS = {"1h": "1h", "4h": "4h", "1d": "1day"}


def to_api_symbol(pair: str) -> str:
    pair = pair.upper().replace("/", "")
    return f"{pair[:3]}/{pair[3:]}"


def parse_response(body: dict) -> pd.DataFrame:
    if body.get("status") == "error":
        raise RuntimeError(f"Twelve Data error: {body.get('message')}")
    df = pd.DataFrame(body["values"]).rename(columns={"datetime": "timestamp"})
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.set_index("timestamp").sort_index()
    return drop_closed_market(df[["open", "high", "low", "close"]].astype(float))


def drop_closed_market(df: pd.DataFrame) -> pd.DataFrame:
    """Remove candles from when the forex market is closed (index in UTC).

    The market closes on Friday around 21:00-22:00 UTC and reopens on Sunday
    around 21:00-22:00 UTC. Some data feeds still print flat quotes in between;
    they would distort ATR, MACD and the backtest, so they are dropped.
    """
    t = df.index
    closed = (t.dayofweek == 5) | ((t.dayofweek == 6) & (t.hour < 20)) | ((t.dayofweek == 4) & (t.hour >= 22))
    return df[~closed]


def to_utc(df: pd.DataFrame, source_tz: str) -> pd.DataFrame:
    """Convert a naive local-time index to naive UTC."""
    out = df.copy()
    out.index = out.index.tz_localize(source_tz).tz_convert("UTC").tz_localize(None)
    out.index.name = "timestamp"
    return out


def download(pair: str, timeframe: str = "4h", bars: int = 5000, api_key: Optional[str] = None,
             session: Optional[requests.Session] = None) -> pd.DataFrame:
    key = api_key or os.getenv("TWELVE_DATA_API_KEY")
    if not key:
        raise RuntimeError("Set TWELVE_DATA_API_KEY in .env (free key at twelvedata.com)")
    http = session or requests.Session()
    resp = http.get(API_URL, params={"symbol": to_api_symbol(pair), "interval": INTERVALS[timeframe],
                                     "outputsize": bars, "apikey": key, "timezone": "UTC"}, timeout=30)
    resp.raise_for_status()
    return parse_response(resp.json())


def save(df: pd.DataFrame, path: str) -> None:
    df.reset_index().to_csv(path, index=False)
