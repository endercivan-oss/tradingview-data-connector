"""Strategy search: tune on old data, judge on newer data the tuning never saw.

For every strategy:
1. Try each parameter set in its (small) grid on the first ``split`` share of
   every pair's history (in-sample). The same parameters are used on all pairs.
2. Keep the parameter set with the highest total R in-sample.
3. Report how that set did on the remaining history (out-of-sample).

Strategies are ranked by out-of-sample results. A strategy "passes" only if it
made money both in- and out-of-sample, with enough trades to mean something.
"""

import json
import os
from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

from .backtest import Result, Trade, load_csv, run_backtest
from .strategies import PARAM_GRIDS, STRATEGIES

MIN_OOS_TRADES = 30
MIN_OOS_PF = 1.1


@dataclass
class Candidate:
    name: str
    params: dict
    in_sample: dict
    out_sample: dict
    per_pair_oos: Dict[str, dict]

    @property
    def passes(self) -> bool:
        return (self.in_sample["total_r"] > 0 and self.out_sample["total_r"] > 0
                and self.out_sample["trades"] >= MIN_OOS_TRADES
                and self.out_sample["profit_factor"] >= MIN_OOS_PF)


def load_pairs(data_dir: str, timeframe: str = "4h") -> Dict[str, pd.DataFrame]:
    out = {}
    for fn in sorted(os.listdir(data_dir)):
        if fn.endswith(f"_{timeframe}.csv"):
            out[fn.split("_")[0]] = load_csv(os.path.join(data_dir, fn))
    if not out:
        raise FileNotFoundError(f"No *_{timeframe}.csv files in {data_dir}")
    return out


def _combine(trades: List[Trade], risk_pct: float) -> dict:
    return Result(sorted(trades, key=lambda t: t.exit_time), risk_pct).stats()


def evaluate(name: str, params: dict, pairs: Dict[str, pd.DataFrame], split: float, risk_pct: float = 1.0):
    """Return (in-sample trades, out-of-sample trades by pair) for one parameter set."""
    strat = STRATEGIES[name]
    is_trades: List[Trade] = []
    oos: Dict[str, List[Trade]] = {}
    for pair, df in pairs.items():
        cut = df.index[int(len(df) * split)]
        res = run_backtest(df, strat(df, **params), pair, params["stop_atr"], params["rr"], risk_pct=risk_pct,
                           breakeven_r=params.get("breakeven_r"),
                           max_bars=params.get("max_bars"))
        is_trades += [t for t in res.trades if t.entry_time < cut]
        oos[pair] = [t for t in res.trades if t.entry_time >= cut]
    return is_trades, oos


def search(pairs: Dict[str, pd.DataFrame], split: float = 0.6, risk_pct: float = 1.0) -> List[Candidate]:
    candidates = []
    for name, grid in PARAM_GRIDS.items():
        best = None
        for params in grid:
            is_trades, oos = evaluate(name, params, pairs, split, risk_pct)
            total = sum(t.r for t in is_trades)
            if best is None or total > best[0]:
                best = (total, params, is_trades, oos)
        _, params, is_trades, oos = best
        all_oos = [t for ts in oos.values() for t in ts]
        candidates.append(Candidate(
            name, params, _combine(is_trades, risk_pct), _combine(all_oos, risk_pct),
            {p: _combine(ts, risk_pct) for p, ts in oos.items()},
        ))
    candidates.sort(key=lambda c: (c.passes, c.out_sample["total_r"]), reverse=True)
    return candidates


def save_winner(c: Candidate, path: str, split: float) -> None:
    with open(path, "w") as f:
        json.dump({"strategy": c.name, "params": c.params, "split": split,
                   "in_sample": c.in_sample, "out_of_sample": c.out_sample,
                   "passes": c.passes}, f, indent=2)
