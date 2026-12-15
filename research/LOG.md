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

## 2026-12-15: data fix (all earlier results void)

- **Bug found:** the CSVs in `data/` were in Sydney time, not UTC. Since
  January 2026 they also contained 535 fake weekend candles, printed while the
  market was closed (half the normal range). The last candle was still
  forming when the file was saved.
- **Fix:**
  - timestamps converted to UTC
  - closed-market candles removed (`data.drop_closed_market`, also applied to
    future downloads)
  - the forming candle dropped
  - Each pair now has ~4,464 candles, so the walk-forward has 4 periods
    instead of 6; the rule (2000 train / 500 test) is unchanged.
- **Effect:** on clean data **no strategy passes**.

  | Strategy | Checks | Walk-forward |
  |---|---|---|
  | macd_trend (the "winner" so far) | 2/8 | -3.0R |
  | rsi_reversal (best) | 5/8 | +34.0R |
  | bollinger_range | 3/8 | -11.0R |
  | ma_crossover | 3/8 | -18.1R |
  | trend_pullback | 2/8 | -22.0R |
  | donchian_breakout | 1/8 | -19.4R |

  rsi_reversal is fragile: it loses with 2× spread, only 17% of its settings
  are profitable, and +28R of it comes from one period. v1–v3 were measured
  on bad data; they are archived in `research/versions-before-data-fix.json`.

## 2026-12-15: regime filters, six pre-registered experiments

Plan written before running: `research/PLAN-2026-12-15.md`. Results are in
`research/results-2026-12-15.json`.

| # | Strategy + filter | Before | After | Walk-forward | Trades | PF | Result |
|---|---|---|---|---|---|---|---|
| E1 | macd_trend + ADX ≥ 25 | 2/8 | 2/8 | -4.0R | 31 | 0.83 | fail |
| E2 | ma_crossover + ADX ≥ 25 | 3/8 | 5/8 | +4.3R | 22 | 1.26 | fail (too few trades) |
| E3 | trend_pullback + ADX ≥ 25 | 2/8 | 1/8 | -10.0R | 66 | 0.79 | fail |
| E4 | donchian_breakout + ADX ≥ 25 | 1/8 | 1/8 | -30.6R | 165 | 0.74 | fail |
| E5 | rsi_reversal + CHOP ≥ 61.8 | 5/8 | 2/8 | -2.0R | 5 | 0.50 | fail |
| E6 | bollinger_range + CHOP ≥ 61.8 | 3/8 | 2/8 | 0.0R | 0 | 0 | fail |

- **Learned:**
  - On clean 4h data for 4 majors (2024–2026), none of the simple
    textbook strategies beats costs, with or without a regime filter.
  - The ADX filter helps the MA crossover's quality but leaves too few
    trades to judge.
  - Measuring CHOP on the signal candle doesn't suit reversal entries:
    oversold/overbought candles come right after directional moves, so
    CHOP is low there.
- **Next ideas:**
  - more data per test, either a longer history or more pairs (EURJPY,
    GBPJPY, USDCAD, NZDUSD), so filtered strategies keep 50+ trades
  - measure the regime on a higher timeframe (daily ADX/CHOP) instead of
    on the signal candle
  - the daily timeframe itself
