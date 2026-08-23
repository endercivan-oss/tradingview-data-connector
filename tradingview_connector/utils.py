"""Utility functions for TradingView connector"""

from datetime import datetime
from typing import List


def format_timestamp(dt: datetime) -> str:
    """Format datetime to ISO format"""
    return dt.isoformat()


def parse_timeframe(timeframe: str) -> tuple:
    """
    Parse timeframe string.

    Args:
        timeframe: Timeframe string (e.g., '1D', '5m', '1h')

    Returns:
        Tuple of (value, unit)
    """
    value = int("".join(filter(str.isdigit, timeframe)))
    unit = "".join(filter(str.isalpha, timeframe)).lower()
    return value, unit


def validate_symbol(symbol: str) -> bool:
    """Validate trading symbol format"""
    return len(symbol) > 0 and len(symbol) <= 10
