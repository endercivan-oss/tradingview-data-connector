"""Current trade signal with entry, stop, target and position size."""

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from . import indicators as ind
from .strategies import STRATEGIES


@dataclass
class Signal:
    pair: str
    bar_time: pd.Timestamp
    direction: int  # +1 buy, -1 sell, 0 none
    entry: float
    stop: float
    target: float
    units: float
    risk_amount: float

    @property
    def lots(self) -> float:
        return self.units / 100_000

    def describe(self) -> str:
        if self.direction == 0:
            return f"{self.pair}: no trade on the candle that closed {self.bar_time}. Wait."
        side = "BUY" if self.direction == 1 else "SELL"
        return (f"{self.pair}: {side} (candle closed {self.bar_time})\n"
                f"  entry  ~ {self.entry:.5f}  (next candle's open)\n"
                f"  stop     {self.stop:.5f}\n"
                f"  target   {self.target:.5f}\n"
                f"  size     {self.units:,.0f} units = {self.lots:.2f} lots, risking {self.risk_amount:,.2f}")


def position_units(pair: str, price: float, stop_distance: float, risk_amount: float) -> float:
    """Units so that hitting the stop loses ``risk_amount`` in a USD account.

    Works for pairs quoted in USD (EURUSD) and pairs with USD as base (USDJPY).
    """
    pair = pair.upper()
    if pair.endswith("USD"):
        return risk_amount / stop_distance
    if pair.startswith("USD"):
        return risk_amount * price / stop_distance
    raise ValueError(f"Position sizing supports USD pairs only, got {pair}")


def current_signal(df: pd.DataFrame, pair: str, strategy: str, params: dict,
                   balance: float = 10_000, risk_pct: float = 1.0) -> Signal:
    """Signal from the last *closed* candle in ``df`` (drop a still-forming candle first)."""
    sig = STRATEGIES[strategy](df, **params)
    a = ind.atr(df).iloc[-1]
    d = int(sig.iloc[-1])
    price = float(df["close"].iloc[-1])
    dist = params["stop_atr"] * a
    risk = balance * risk_pct / 100
    units = position_units(pair, price, dist, risk) if d else 0.0
    return Signal(pair.upper(), df.index[-1], d, price, price - d * dist,
                  price + d * params["rr"] * dist, units, risk if d else 0.0)
