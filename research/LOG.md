# Research log

One entry per weekly experiment. Newest at the bottom.

## 2026-12-14: break-even stop (v2, accepted)

- **Hypothesis:** 31% of losing trades were +1R in profit before losing.
  Moving the stop to entry at +1R should turn some of them into break-even
  trades.
- **Result:** accepted.
  - Checks: 7/8, up from 5/8.
  - Walk-forward: +10.0R, up from +7.5R.
  - Profit factor: 1.14, up from 1.08.
  - Chance of loss: 30%, down from 39%.
- **Learned:** protecting trades that are already in profit helps this
  strategy. The one failing check is the Monte Carlo chance of loss (30%,
  needs < 25%).
- **Next idea:** the brief shows the longest-held trades make most of the
  profit, so a time limit (`max_bars`) will probably hurt. Look at a
  break-even level other than 1.0R, or at a filter that removes weak trades
  (AUDUSD is the only losing pair).

## 2026-12-15: ADX trend filter, ADX ≥ 25 (v3, rejected)

- **Hypothesis:** BabyPips repeats that trend tools lose in ranging markets.
  macd_trend lost in 2 of 6 walk-forward folds. Skipping signals when ADX(14)
  is under 25 should remove range trades. The value 25 was fixed before the
  run (BabyPips' standard), and only one value was tried.
- **Result:** rejected by the gate. Walk-forward fell to +9.0R from +10.0R.

  | | v2 | v3 |
  |---|---|---|
  | Checks passed | 7/8 | 8/8 (all) |
  | Profit factor | 1.14 | 1.37 |
  | Chance of loss | 30% | 18% |
  | Worst-5% drawdown | 23.6% | 13.2% |
  | R per trade | +0.06R | +0.17R |
  | Unseen trades | 162 | 54 |
  | Walk-forward folds (R) | -7, +7, -4, +1, +2, +11 | -1, +8, -1, 0, -7, +10 |

- **Learned:** the filter makes each trade much better and the account much
  safer, but it cuts two-thirds of the trades, so total R is slightly lower.
  v3 also looks fragile:
  - 54 trades is barely over the 50 minimum.
  - Only 3/6 folds were profitable (the minimum).
  - Fold 5 swung from +2R to -7R.
- **The gate:** it compares total R, which penalises a filter that trades
  less. Whether to compare R per trade or risk-adjusted return instead is a
  real question. But changing the rule right after seeing this result would
  be moving the goalposts. If the gate is changed, it must be decided by the
  owner, written down first, and applied to future experiments only. v3
  stays rejected.
- **Next idea:** a milder filter (ADX ≥ 20, BabyPips' "range below 20" line),
  or CHOP > 61.8 as the regime test, to keep more trades.
- **Owner's decision (2026-12-15):** the gate stays as it is: total
  walk-forward R must improve. Research sessions must not propose changing it.
