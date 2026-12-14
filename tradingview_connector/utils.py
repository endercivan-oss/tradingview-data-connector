"""Utility functions for the TradingView connector."""

import re
from datetime import datetime
from typing import Optional, Tuple

# User-facing timeframe -> TradingView resolution string.
_UNIT_MINUTES = {"m": 1, "h": 60}
_TV_UNITS = {"d": "D", "w": "W", "mo": "M", "M": "M"}

MAX_BARS = 5000

_TIMEFRAME_RE = re.compile(r"^\s*(\d+)\s*(m|h|d|w|mo|M)\s*$", re.IGNORECASE)
_SYMBOL_RE = re.compile(r"^(?:[A-Z0-9_.]+:)?[A-Z0-9_.!/&-]+$")


def format_timestamp(dt: datetime) -> str:
    """Format datetime to ISO format."""
    return dt.isoformat()


def parse_timeframe(timeframe: str) -> Tuple[int, str]:
    """Split a timeframe like ``'15m'``, ``'4h'``, ``'1D'`` or ``'1mo'`` into (value, unit).

    Units are ``m`` (minute), ``h`` (hour), ``d`` (day), ``w`` (week) and
    ``mo`` (month). A bare ``M`` also means month, so ``'1M'`` is one month.
    """
    match = _TIMEFRAME_RE.match(timeframe or "")
    if not match:
        raise ValueError(f"Unrecognised timeframe: {timeframe!r}")
    value = int(match.group(1))
    raw_unit = match.group(2)
    unit = "mo" if raw_unit in ("M", "mo", "MO", "Mo", "mO") else raw_unit.lower()
    if value <= 0:
        raise ValueError(f"Timeframe value must be positive: {timeframe!r}")
    return value, unit


def to_tv_interval(timeframe: str) -> str:
    """Convert a timeframe to TradingView's resolution string.

    Minutes and hours become a number of minutes (``'1h'`` -> ``'60'``); days,
    weeks and months use TradingView's suffixes (``'1D'``, ``'1W'``, ``'1M'``).
    """
    value, unit = parse_timeframe(timeframe)
    if unit in _UNIT_MINUTES:
        return str(value * _UNIT_MINUTES[unit])
    return f"{value}{_TV_UNITS[unit]}"


def normalize_symbol(symbol: str, exchange: Optional[str] = None) -> str:
    """Return ``EXCHANGE:SYMBOL`` in upper case.

    If ``symbol`` already has an exchange prefix it wins over ``exchange``.
    Without either, the bare symbol is returned and TradingView picks its
    default listing.
    """
    sym = symbol.strip().upper()
    if ":" in sym or not exchange:
        return sym
    return f"{exchange.strip().upper()}:{sym}"


def validate_symbol(symbol: str) -> bool:
    """Check that a symbol (optionally ``EXCHANGE:``-prefixed) looks valid."""
    if not symbol or len(symbol) > 64:
        return False
    return bool(_SYMBOL_RE.match(symbol.strip().upper()))
