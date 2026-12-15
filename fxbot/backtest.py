"""Bar-by-bar backtester with conservative fills.

Rules:
- A signal on bar i (known only once bar i closes) enters at bar i+1's open.
- The spread is paid on entry: buys fill at open + spread, sells at open - spread.
- Stop = entry -/+ stop_atr * ATR(14) of bar i; target = rr * stop distance.
- If a bar touches both stop and target, the stop is assumed to fill first.
- If a bar opens beyond the stop (a gap), the exit is at that worse open.
- Optional break-even: once a trade has been ``breakeven_r`` R in profit at a
  candle's close-out, the stop moves to the entry price from the *next* candle
  (inside one candle the order of high and low is unknown).
- Optional time limit: a trade still open after ``max_bars`` candles is closed
  at the close of that candle.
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
    pair: str = ""
    mae_r: float = 0.0  # furthest the trade went against us, in R
    mfe_r: float = 0.0  # furthest the trade went in our favour, in R
    bars_held: int = 0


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
                 atr_len: int = 14, breakeven_r: Optional[float] = None,
                 max_bars: Optional[int] = None) -> Result:
    spread = (DEFAULT_SPREAD_PIPS.get(pair.upper(), 1.5) if spread_pips is None else spread_pips) * pip_size(pair)
    a = ind.atr(df, atr_len).to_numpy()
    o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    sig = signals.reindex(df.index).fillna(0).to_numpy()
    times = df.index if isinstance(df.index, pd.DatetimeIndex) else pd.to_datetime(df["timestamp"])
    result = Result(risk_pct=risk_pct)
    pos: Optional[Trade] = None
    risk = 0.0
    entry_i = 0

    def step(i: int) -> bool:
        """Process bar i for the open position. Returns True if it closed."""
        nonlocal pos
        d = pos.direction
        adverse = (pos.entry - l[i]) if d == 1 else (h[i] - pos.entry)
        favour = (h[i] - pos.entry) if d == 1 else (pos.entry - l[i])
        gap_stop = i > entry_i and ((d == 1 and o[i] <= pos.stop) or (d == -1 and o[i] >= pos.stop))
        if gap_stop:
            exit_px, reason = o[i], "stop (gap)"
        elif (d == 1 and l[i] <= pos.stop) or (d == -1 and h[i] >= pos.stop):
            exit_px, reason = pos.stop, ("stop" if pos.stop != pos.entry else "breakeven")
        elif favour >= rr * risk:
            exit_px, reason = pos.target, "target"
        elif max_bars is not None and i - entry_i + 1 >= max_bars:
            exit_px, reason = c[i], "time"
        else:
            pos.mae_r = max(pos.mae_r, adverse / risk)
            pos.mfe_r = max(pos.mfe_r, favour / risk)
            if breakeven_r is not None and favour >= breakeven_r * risk:
                pos.stop = pos.entry  # takes effect from the next candle
            return False
        pos.r = d * (exit_px - pos.entry) / risk
        if reason == "time":
            pos.mae_r = max(pos.mae_r, adverse / risk)
            pos.mfe_r = max(pos.mfe_r, favour / risk)
        elif pos.r < 0:  # stopped: the stop (or gap) is the worst point; ignore the bar's other side
            pos.mae_r = max(pos.mae_r, -pos.r)
        else:          # target: the stop was not touched, so the bar's adverse side counts
            pos.mae_r = max(pos.mae_r, adverse / risk)
            pos.mfe_r = max(pos.mfe_r, pos.r)
        pos.exit, pos.exit_time, pos.reason = exit_px, times[i], reason
        pos.bars_held = i - entry_i + 1
        result.trades.append(pos)
        pos = None
        return True

    for i in range(len(df)):
        if pos is not None:
            step(i)
        # Enter at this bar's open on the previous bar's signal.
        if pos is None and i > 0 and sig[i - 1] != 0 and not np.isnan(a[i - 1]):
            d = int(sig[i - 1])
            entry = o[i] + d * spread
            risk = stop_atr * a[i - 1]
            pos = Trade(d, times[i], entry, entry - d * risk, entry + d * rr * risk, pair=pair.upper())
            entry_i = i
            step(i)  # the entry bar itself can hit the stop or target
    return result


def load_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    return df[["open", "high", "low", "close"]].astype(float)
