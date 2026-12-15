"""Material for the weekly AI research loop (see research/PLAYBOOK.md).

``brief()`` collects, in one text, what a researcher needs to pick the next
experiment: the current version and which checks it fails, what the trade
memory says, every experiment already tried, and the levers that can be
changed without writing code.
"""

from typing import Dict

import pandas as pd

from . import versions
from .validate import memory_insights, validate

# Settings an experiment can change through ``--change`` with no code edit.
LEVERS = {
    "breakeven_r": "move the stop to entry once a trade is this many R in profit (e.g. 0.75, 1.0, 1.5)",
    "max_bars": "close a trade still open after this many candles, at the candle's close (e.g. 12, 20, 30)",
    "stop_atr": "stop distance in ATRs; fixes it instead of letting walk-forward choose 1.5 or 2.0",
    "rr": "target as a multiple of the stop; fixes it instead of letting walk-forward choose 1.5/2/3",
    "adx_min": "only take signals when ADX(14) is at least this (e.g. 20, 25): skip ranging markets",
    "chop_min": "only take signals when Choppiness(14) is at least this (61.8 = ranging): for range strategies",
    "chop_max": "only take signals when Choppiness(14) is at most this (38.2 = trending): for trend strategies",
    "trend": "macd_trend only: EMA length of the trend filter (default 200)",
}


def brief(pairs: Dict[str, pd.DataFrame], reg: dict = None) -> str:
    reg = reg or versions.load()
    cur = versions.current(reg)
    if cur is None:
        return "No current version. Run: python -m fxbot experiment --init"
    r = cur["result"]
    lines = [f"# Research brief", "",
             f"Current version: {cur['id']} ({cur['strategy']}), change from the plain strategy: "
             f"{cur['change'] or 'none'}",
             f"Score {r['score']}/8, walk-forward {r['walk_forward_r']:+.1f}R over {r['trades']} trades, "
             f"PF {r['profit_factor']:.2f}, win rate {r['win_rate']:.0f}%, "
             f"chance of loss {r['mc_loss_prob']:.0%}, worst-5% drawdown {r['mc_dd95']:.1f}%",
             "Walk-forward folds (R): " + ", ".join(f"{x:+.1f}" for x in r["folds_r"]), "",
             "## Checks"]
    for name, c in r["checks"].items():
        lines.append(f"- {'PASS' if c['passed'] else 'FAIL'} {name}: {c['value']}")

    v = validate(cur["strategy"], pairs, extra=cur["change"])
    lines += ["", "## Trade memory (unseen walk-forward trades)"]
    lines += [f"- {x}" for x in memory_insights(v.trades)]

    lines += ["", "## Experiments already tried (do not repeat)"]
    for e in reg["versions"]:
        er = e["result"]
        lines.append(f"- {e['id']} {e['status']}: change {e['change'] or '-'} -> {er['score']}/8, "
                     f"WF {er['walk_forward_r']:+.1f}R, PF {er['profit_factor']:.2f}, "
                     f"loss chance {er['mc_loss_prob']:.0%}. Hypothesis: {e['hypothesis']}"
                     + (f" Verdict: {e['verdict']}" if e.get("verdict") else ""))

    lines += ["", "## Levers (use with: python -m fxbot experiment --change '{...}' --hypothesis '...')"]
    lines += [f"- {k}: {d}" for k, d in LEVERS.items()]
    lines += ["", "A change is merged into the current version's change. One lever per experiment."]
    return "\n".join(lines)
