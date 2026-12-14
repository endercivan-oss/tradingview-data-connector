"""Bar-by-bar backtester with conservative fills.

Rules:
- A signal on bar i (known only once bar i closes) enters at bar i+1's open.
- The spread is paid on entry: buys fill at open + spread, sells at open - spread.
- Stop = entry -/+ stop_atr * ATR(14) of bar i; target = rr * stop distance.
- If a bar touches both stop and target, the stop is assumed to fill first.
- If a bar opens beyond the stop (a gap), the exit is at that worse open.
- One position per pair at a time; signals while in a trade are ignored.

Results are in R (multiples of the amount risked), so they are independent of
account currency. Equity compounds at ``risk_pct`` per trade.
"""

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd

from . import indicators as ind

PIP = {"JPY": 0.01}
DEFAULT_SPREAD_PIPS = {"EURUSD": 1.0, "GBPUSD": 1.5, "USDJPY": 1.2, "AUDUSD": 1.2}


def pip_size(pair: str) -> float:
    return PIP.get(pair[-3:].upper(), 0.0001)


@dataclass
class Trade:
    direction: int
    entry_time: pd.Timestamp
    entry: float
    stop: float
    target: float
    exit_time: Optional[pd.Timestamp] = None
    exit: Optional[float] = None
    reason: str = ""
    r: float = 0.0


@dataclass
class Result:
    trades: List[Trade] = field(default_factory=list)
    risk_pct: float = 1.0

    @property
    def r_values(self) -> np.ndarray:
        return np.array([t.r for t in self.trades])

    def equity_curve(self) -> np.ndarray:
        return np.cumprod(np.concatenate([[1.0], 1 + self.r_values * self.risk_pct / 100]))

    def stats(self) -> dict:
        r = self.r_values
        n = len(r)
        if n == 0:
            return {"trades": 0, "win_rate": 0.0, "total_r": 0.0, "avg_r": 0.0,
                    "profit_factor": 0.0, "return_pct": 0.0, "max_dd_pct": 0.0}
        eq = self.equity_curve()
        dd = 1 - eq / np.maximum.accumulate(eq)
        gains, losses = r[r > 0].sum(), -r[r < 0].sum()
        return {
            "trades": n,
            "win_rate": float((r > 0).mean() * 100),
            "total_r": float(r.sum()),
            "avg_r": float(r.mean()),
            "profit_factor": float(gains / losses) if losses > 0 else float("inf"),
            "return_pct": float((eq[-1] - 1) * 100),
            "max_dd_pct": float(dd.max() * 100),
        }


def run_backtest(df: pd.DataFrame, signals: pd.Series, pair: str, stop_atr: float = 1.5,
                 rr: float = 2.0, spread_pips: Optional[float] = None, risk_pct: float = 1.0,
                 atr_len: int = 14) -> Result:
    spread = (DEFAULT_SPREAD_PIPS.get(pair.upper(), 1.5) if spread_pips is None else spread_pips) * pip_size(pair)
    a = ind.atr(df, atr_len).to_numpy()
    o, h, l = df["open"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy()
    sig = signals.reindex(df.index).fillna(0).to_numpy()
    times = df.index if isinstance(df.index, pd.DatetimeIndex) else pd.to_datetime(df["timestamp"])
    result = Result(risk_pct=risk_pct)
    pos: Optional[Trade] = None
    risk = 0.0

    for i in range(len(df)):
        if pos is not None:
            d = pos.direction
            exit_px = reason = None
            if d == 1 and o[i] <= pos.stop:
                exit_px, reason = o[i], "stop (gap)"
            elif d == -1 and o[i] >= pos.stop:
                exit_px, reason = o[i], "stop (gap)"
            elif (d == 1 and l[i] <= pos.stop) or (d == -1 and h[i] >= pos.stop):
                exit_px, reason = pos.stop, "stop"
            elif (d == 1 and h[i] >= pos.target) or (d == -1 and l[i] <= pos.target):
                exit_px, reason = pos.target, "target"
            if exit_px is not None:
                pos.exit, pos.exit_time, pos.reason = exit_px, times[i], reason
                pos.r = d * (exit_px - pos.entry) / risk
                result.trades.append(pos)
                pos = None

        # Enter at this bar's open on the previous bar's signal.
        if pos is None and i > 0 and sig[i - 1] != 0 and not np.isnan(a[i - 1]):
            d = int(sig[i - 1])
            entry = o[i] + d * spread
            risk = stop_atr * a[i - 1]
            pos = Trade(d, times[i], entry, entry - d * risk, entry + d * rr * risk)
            # The entry bar itself can hit the stop or target.
            if (d == 1 and l[i] <= pos.stop) or (d == -1 and h[i] >= pos.stop):
                pos.exit, pos.exit_time, pos.reason, pos.r = pos.stop, times[i], "stop", -1.0
                result.trades.append(pos)
                pos = None
            elif (d == 1 and h[i] >= pos.target) or (d == -1 and l[i] <= pos.target):
                pos.exit, pos.exit_time, pos.reason, pos.r = pos.target, times[i], "target", rr
                result.trades.append(pos)
                pos = None
    return result


def load_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    return df[["open", "high", "low", "close"]].astype(float)
