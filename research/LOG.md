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
