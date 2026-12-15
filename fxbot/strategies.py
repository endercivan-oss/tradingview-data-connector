"""Candidate strategies, each a classic setup taught in BabyPips School.

A strategy takes OHLC candles and its parameters and returns a Series of entry
signals for each closed bar: +1 = buy at the next bar's open, -1 = sell, 0 = none.
Exits are handled by the backtester (ATR stop-loss and a reward:risk target), so
every strategy is judged by the same risk rules.
"""

import functools
from typing import Callable, Dict, List, Optional

import pandas as pd

from . import indicators as ind


def trend_pullback(df, ema_fast=50, ema_slow=200, rsi_len=14, rsi_pull=40, **_):
    """Trade with the trend after a pullback: RSI dips then turns back."""
    fast, slow = ind.ema(df["close"], ema_fast), ind.ema(df["close"], ema_slow)
    r = ind.rsi(df["close"], rsi_len)
    up = (df["close"] > slow) & (fast > slow)
    down = (df["close"] < slow) & (fast < slow)
    long_ = up & ind.crossed_above(r, rsi_pull)
    short = down & ind.crossed_below(r, 100 - rsi_pull)
    return long_.astype(int) - short.astype(int)


def ma_crossover(df, fast=20, slow=50, trend=200, **_):
    """Moving-average crossover, only in the direction of the long-term trend."""
    f, s, t = ind.ema(df["close"], fast), ind.ema(df["close"], slow), ind.ema(df["close"], trend)
    long_ = ind.crossed_above(f, s) & (df["close"] > t)
    short = ind.crossed_below(f, s) & (df["close"] < t)
    return long_.astype(int) - short.astype(int)


def donchian_breakout(df, lookback=20, **_):
    """Breakout of the highest high / lowest low of the last N bars."""
    hi = df["high"].rolling(lookback).max().shift()
    lo = df["low"].rolling(lookback).min().shift()
    long_ = (df["close"] > hi) & (df["close"].shift() <= hi.shift())
    short = (df["close"] < lo) & (df["close"].shift() >= lo.shift())
    return long_.astype(int) - short.astype(int)


def macd_trend(df, trend=200, **_):
    """MACD line crossing its signal line, in the direction of the 200 EMA."""
    line, sig = ind.macd(df["close"])
    t = ind.ema(df["close"], trend)
    long_ = ind.crossed_above(line, sig) & (line < 0) & (df["close"] > t)
    short = ind.crossed_below(line, sig) & (line > 0) & (df["close"] < t)
    return long_.astype(int) - short.astype(int)


def bollinger_range(df, bb_len=20, bb_k=2.0, adx_max=20, **_):
    """Range trading: fade moves back inside the Bollinger Bands when ADX says no trend."""
    lower, _mid, upper = ind.bollinger(df["close"], bb_len, bb_k)
    ranging = ind.adx(df) < adx_max
    long_ = ranging & ind.crossed_above(df["close"], lower)
    short = ranging & ind.crossed_below(df["close"], upper)
    return long_.astype(int) - short.astype(int)


def rsi_reversal(df, rsi_len=14, low=30, **_):
    """Classic oscillator rule: buy when RSI leaves oversold, sell when it leaves overbought."""
    r = ind.rsi(df["close"], rsi_len)
    return ind.crossed_above(r, low).astype(int) - ind.crossed_below(r, 100 - low).astype(int)


def with_filters(fn: Callable[..., pd.Series]) -> Callable[..., pd.Series]:
    """Add the optional filters every strategy shares (off unless set).

    - ``adx_min``: keep a signal only if ADX(14) on its candle is at least this
      value, i.e. the market is trending (BabyPips: ADX under 20 = range,
      over 25 = trend; trend tools lose in ranges).
    - ``chop_min`` / ``chop_max``: keep a signal only if the Choppiness Index(14)
      is at least / at most this value (BabyPips: above 61.8 = choppy range,
      below 38.2 = trend). Range strategies use ``chop_min``.
    """
    @functools.wraps(fn)
    def run(df, adx_min: Optional[float] = None, chop_min: Optional[float] = None,
            chop_max: Optional[float] = None, **params):
        sig = fn(df, **params)
        keep = pd.Series(True, index=df.index)
        if adx_min is not None:
            keep &= ind.adx(df) >= adx_min
        if chop_min is not None or chop_max is not None:
            c = ind.chop(df)
            if chop_min is not None:
                keep &= c >= chop_min
            if chop_max is not None:
                keep &= c <= chop_max
        return sig.where(keep, 0).astype(int)
    return run


STRATEGIES: Dict[str, Callable[..., pd.Series]] = {name: with_filters(fn) for name, fn in {
    "trend_pullback": trend_pullback,
    "ma_crossover": ma_crossover,
    "donchian_breakout": donchian_breakout,
    "macd_trend": macd_trend,
    "bollinger_range": bollinger_range,
    "rsi_reversal": rsi_reversal,
}.items()}

# Deliberately small grids: the more combinations tried, the more a "winner" is luck.
_RISK_GRID = [{"stop_atr": s, "rr": r} for s in (1.5, 2.0) for r in (1.5, 2.0, 3.0)]

PARAM_GRIDS: Dict[str, List[dict]] = {
    "trend_pullback": [dict(rsi_pull=p, **g) for p in (40, 45) for g in _RISK_GRID],
    "ma_crossover": [dict(fast=f, slow=s, **g) for f, s in ((10, 30), (20, 50)) for g in _RISK_GRID],
    "donchian_breakout": [dict(lookback=n, **g) for n in (20, 55) for g in _RISK_GRID],
    "macd_trend": [dict(**g) for g in _RISK_GRID],
    "bollinger_range": [dict(adx_max=a, **g) for a in (20, 25) for g in _RISK_GRID],
    "rsi_reversal": [dict(low=l, **g) for l in (25, 30) for g in _RISK_GRID],
}
