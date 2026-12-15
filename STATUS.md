# Project status (handoff for a new session)

Last updated: 2026-12-15. Branch: `claude/great-mccarthy-qecroi`
(`main` only has a README).

## What this is

A forex bot built on BabyPips School rules. It has:

- a backtester
- a strategy search
- strict 8-check validation
- a version registry
- a weekly AI research loop
- an OANDA **demo-only** trader

Read these first:

- `README.md`
- `research/PLAYBOOK.md`
- `research/LOG.md`, newest entries at the bottom
- `research/BABYPIPS.md`

## Where things stand

- **Data fixed on 2026-12-15:** the CSVs were in Sydney time and contained
  fake weekend candles. They are now UTC and clean, about 4,464 4h candles
  per pair. All earlier results are void; the old registry is in
  `research/versions-before-data-fix.json`.
- **No strategy passes validation on clean data.** The best is rsi_reversal
  at 5/8, which is fragile; macd_trend is 2/8. Six pre-registered regime
  filter experiments all failed (`research/results-2026-12-15.json`).
- **The live trader has safety rules:**
  - drawdown brake
  - spread filter
  - USD correlation cap
  - slippage log
  - break-even and time exit
- **Tests:** 52, all passing. Run them with
  `python -m unittest discover -s tests`.

## Open items

1. **OANDA practice token is rejected (401).** The owner must create a new
   token under their *fxTrade Practice* account. It is saved as a network
   secret on the cloud environment `tradingview-data-connector`; set
   `OANDA_API_TOKEN=proxy-injected` when running.
2. **Next research step** (from LOG "Next ideas"):
   - more pairs (EURJPY, GBPJPY, USDCAD, NZDUSD) and/or the daily timeframe,
     so filtered strategies keep 50+ unseen trades
   - measure the regime on the daily chart
   - pre-register at most 3 experiments per run (see PLAYBOOK)
3. **Weekly research scheduled task:** "Forex bot weekly research",
   Saturdays 11:23 Istanbul time. It opens a PR against this branch and
   never merges.

## Owner's decisions

- Demo only, never real money until a strategy passes 8/8 and runs a month
  on demo.
- Max 2% risk per trade (default 1%).
- The version gate stays as it is: total walk-forward R must improve
  (decided 2026-12-15).
- The owner writes in Turkish; reply in Turkish.
