"""Strict validation: a strategy is approved only if it survives every test.

Tests:
1. Walk-forward: roll through history. Each fold tunes the parameters on the
   previous ``train_bars`` and trades the next ``test_bars`` it never saw. Only
   those unseen trades count.
2. Monte Carlo: resample the unseen trades 2,000 times to see the range of
   outcomes and drawdowns luck alone could produce.
3. Parameter stability: the share of the strategy's parameter grid that is
   profitable over the full history. A lone profitable setting is a warning sign.
4. Cost stress: still profitable with double the normal spread.
"""

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np
import pandas as pd

from .backtest import DEFAULT_SPREAD_PIPS, Result, Trade, run_backtest
from .strategies import PARAM_GRIDS, STRATEGIES

# Gate thresholds.
MIN_TRADES = 50
MIN_FOLD_SHARE = 0.5        # at least half of the walk-forward folds profitable
MIN_PROFIT_FACTOR = 1.1
MIN_GRID_SHARE = 0.6        # at least 60% of parameter settings profitable
MAX_MC_DD95 = 25.0          # 95th-percentile Monte Carlo drawdown, % (at 1% risk)


@dataclass
class Check:
    name: str
    value: str
    passed: bool


@dataclass
class Validation:
    strategy: str
    params: dict
    folds: List[dict]
    oos: dict
    monte_carlo: dict
    grid_share: float
    cost_stress: dict
    checks: List[Check] = field(default_factory=list)
    trades: List[Trade] = field(default_factory=list)

    @property
    def approved(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def score(self) -> int:
        return int(sum(c.passed for c in self.checks))

    def __post_init__(self):
        self.params = {k: (v.item() if hasattr(v, "item") else v) for k, v in self.params.items()}


def _all_trades(name, params, pairs, spread_mult=1.0) -> Dict[str, List[Trade]]:
    strat = STRATEGIES[name]
    out = {}
    for pair, df in pairs.items():
        spread = DEFAULT_SPREAD_PIPS.get(pair, 1.5) * spread_mult
        out[pair] = run_backtest(df, strat(df, **params), pair, params["stop_atr"], params["rr"],
                                 spread_pips=spread, breakeven_r=params.get("breakeven_r"),
                           max_bars=params.get("max_bars")).trades
    return out


def _window(trades: List[Trade], start, end) -> List[Trade]:
    return [t for t in trades if start <= t.entry_time < end]


def _grid(name: str, extra: dict = None) -> List[dict]:
    """The strategy's parameter grid with a fixed change (e.g. break-even) applied to every entry."""
    return [{**g, **(extra or {})} for g in PARAM_GRIDS[name]]


def walk_forward(name: str, pairs: Dict[str, pd.DataFrame], train_bars=2000, test_bars=500, extra: dict = None):
    """Return (folds, unseen trades, parameters chosen per fold)."""
    grid = _grid(name, extra)
    runs = [_all_trades(name, p, pairs) for p in grid]  # signals are causal: run once, slice later
    n = min(len(df) for df in pairs.values())
    folds, oos_trades, chosen = [], [], []
    for test_start in range(train_bars, n - test_bars + 1, test_bars):
        bounds = {p: (df.index[test_start - train_bars], df.index[test_start],
                      df.index[min(test_start + test_bars, len(df) - 1)]) for p, df in pairs.items()}
        train_r = [sum(t.r for p, ts in run.items() for t in _window(ts, bounds[p][0], bounds[p][1]))
                   for run in runs]
        best = int(np.argmax(train_r))
        test = [t for p, ts in runs[best].items() for t in _window(ts, bounds[p][1], bounds[p][2])]
        first = next(iter(bounds.values()))
        folds.append({"test_from": str(first[1].date()), "test_to": str(first[2].date()),
                      "params": grid[best], "trades": len(test), "total_r": float(sum(t.r for t in test)),
                      "profitable": bool(sum(t.r for t in test) > 0)})
        oos_trades += test
        chosen.append(grid[best])
    return folds, sorted(oos_trades, key=lambda t: t.exit_time), chosen


def monte_carlo(r_values: np.ndarray, risk_pct=1.0, runs=2000, seed=7) -> dict:
    if len(r_values) == 0:
        return {"median_return": 0.0, "p5_return": 0.0, "p95_dd": 0.0, "loss_prob": 1.0}
    rng = np.random.default_rng(seed)
    samples = rng.choice(r_values, size=(runs, len(r_values)), replace=True)
    eq = np.cumprod(1 + samples * risk_pct / 100, axis=1)
    eq = np.hstack([np.ones((runs, 1)), eq])
    dd = (1 - eq / np.maximum.accumulate(eq, axis=1)).max(axis=1) * 100
    ret = (eq[:, -1] - 1) * 100
    return {"median_return": float(np.median(ret)), "p5_return": float(np.percentile(ret, 5)),
            "p95_dd": float(np.percentile(dd, 95)), "loss_prob": float((ret < 0).mean())}


def validate(name: str, pairs: Dict[str, pd.DataFrame], params: dict = None, extra: dict = None) -> Validation:
    folds, oos_trades, chosen = walk_forward(name, pairs, extra=extra)
    if params is None:  # the setting walk-forward picked most often
        keys = [tuple(sorted(p.items())) for p in chosen]
        params = dict(max(set(keys), key=keys.count))
    oos = Result(oos_trades).stats()
    mc = monte_carlo(np.array([t.r for t in oos_trades]))

    profitable = 0
    for p in _grid(name, extra):
        profitable += sum(t.r for ts in _all_trades(name, p, pairs).values() for t in ts) > 0
    grid_share = float(profitable) / len(PARAM_GRIDS[name])

    stressed = [t for ts in _all_trades(name, params, pairs, spread_mult=2.0).values() for t in ts]
    cost = Result(sorted(stressed, key=lambda t: t.exit_time)).stats()

    good_folds = sum(f["total_r"] > 0 for f in folds)
    v = Validation(name, params, folds, oos, mc, grid_share, cost, trades=oos_trades)
    checks = [
        Check("Unseen trades", f"{oos['trades']} (need {MIN_TRADES}+)", oos["trades"] >= MIN_TRADES),
        Check("Walk-forward profit", f"{oos['total_r']:+.1f}R", oos["total_r"] > 0),
        Check("Profitable folds", f"{good_folds}/{len(folds)}", good_folds >= MIN_FOLD_SHARE * len(folds)),
        Check("Profit factor", f"{oos['profit_factor']:.2f} (need {MIN_PROFIT_FACTOR}+)",
              oos["profit_factor"] >= MIN_PROFIT_FACTOR),
        Check("Monte Carlo 95% drawdown", f"{mc['p95_dd']:.1f}% (max {MAX_MC_DD95:.0f}%)", mc["p95_dd"] <= MAX_MC_DD95),
        Check("Monte Carlo chance of loss", f"{mc['loss_prob']:.0%}", mc["loss_prob"] < 0.25),
        Check("Parameter stability", f"{grid_share:.0%} of settings profitable", grid_share >= MIN_GRID_SHARE),
        Check("2x spread", f"{cost['total_r']:+.1f}R", cost["total_r"] > 0),
    ]
    v.checks = [Check(c.name, c.value, bool(c.passed)) for c in checks]
    return v


def trade_memory(trades: List[Trade]) -> pd.DataFrame:
    """One row per trade: why it was taken, how it filled and how it moved."""
    return pd.DataFrame([{
        "pair": t.pair, "direction": "buy" if t.direction == 1 else "sell",
        "entry_time": t.entry_time, "entry": t.entry, "stop": t.stop, "target": t.target,
        "exit_time": t.exit_time, "exit": t.exit, "reason": t.reason, "r": round(t.r, 3),
        "mae_r": round(t.mae_r, 3), "mfe_r": round(t.mfe_r, 3), "bars_held": t.bars_held,
    } for t in trades])


def memory_insights(trades: List[Trade]) -> List[str]:
    """Plain-language findings from MAE/MFE, the kind a research loop acts on."""
    if not trades:
        return []
    df = trade_memory(trades)
    losers, winners = df[df.r < 0], df[df.r > 0]
    out = []
    if len(losers):
        near = (losers.mfe_r >= 1.0).mean()
        out.append(f"{near:.0%} of losing trades were at least +1R in profit before turning into a loss.")
    if len(winners):
        out.append(f"Winning trades went on average {winners.mae_r.mean():.2f}R against us before winning.")
    out.append(f"Average trade length: {df.bars_held.mean():.1f} candles "
               f"(winners {winners.bars_held.mean():.1f}, losers {losers.bars_held.mean():.1f}).")
    long_ = df[df.bars_held > df.bars_held.quantile(0.75)]
    if len(long_):
        out.append(f"The longest quarter of trades (over {df.bars_held.quantile(0.75):.0f} candles) "
                   f"made {long_.r.sum():+.1f}R in total, {long_.r.mean():+.2f}R each.")
    by_pair = df.groupby("pair").r.sum().sort_values()
    out.append("Result by pair: " + ", ".join(f"{p} {r:+.1f}R" for p, r in by_pair.items()))
    return out
