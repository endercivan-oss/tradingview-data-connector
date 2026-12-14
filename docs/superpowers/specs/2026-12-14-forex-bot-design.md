# Forex trading bot: design (phase 1, testing only)

## Intent
The user wants a forex bot that will eventually trade real money. Phase 1 builds the
strategy and proves it on real past prices. Live and demo trading come later, once a
broker is chosen. The trading rules come from BabyPips School (trend, pullbacks,
risk management).

## Goals
- A trend-pullback strategy with clear, fixed rules.
- A backtest on real historical prices, with a report the user can judge:
  win rate, net profit, max drawdown, profit factor and every trade.
- A "signal now" command: is there a trade right now, with entry, stop and target.
- Position size computed from account risk (1% per trade by default).
- Structured so a broker connection (OANDA, MT5, ...) plugs in later without
  rewriting the strategy.

## Non-goals (this phase)
- Placing orders with any broker, demo or real.
- Optimising parameters to make past results look good.

## Anti-goals
- A backtest that looks profitable only because it ignores costs or peeks at future
  bars. Every result includes spread costs, and every decision uses only closed bars.
- Any promise of profit. The report shows results; it doesn't sell them.

## Strategy rules (BabyPips-style trend pullback)
- **Trend:** long only when the close is above the 200-period EMA, short only below it.
- **Pullback entry (long):** the 50 EMA is above the 200 EMA, price pulled back so RSI(14)
  dipped below 40, then RSI crosses back above 40. Enter at the next bar's open.
  Short is the mirror (RSI above 60, then crosses back below 60).
- **Stop-loss:** 1.5 × ATR(14) from entry.
- **Take-profit:** 2 × the stop distance (1:2 reward-to-risk).
- **One open trade per pair at a time.**
- **Size:** risk 1% of equity per trade; units = risk amount / stop distance.
- **Costs:** a fixed spread per pair (1 pip for EURUSD by default), charged on entry.
- If a bar touches both stop and target, assume the stop was hit first (pessimistic).

All numbers are settings, with these as defaults.

## Data
- Historical candles from CSV files, or downloaded from Twelve Data with the user's
  free API key (`TWELVE_DATA_API_KEY` in `.env`).
- Sample EURUSD data fetched in this session goes into the repo so tests and a demo
  run work offline.

## Approaches considered
1. **Own small Python engine (chosen).** Few dependencies (pandas, numpy), every rule
   visible and tested, easy to attach a broker later.
2. **A backtesting library (backtrader / backtesting.py).** Faster to start, but
   hides details like fill and cost handling, and backtrader is unmaintained.
3. **MetaTrader 5 Expert Advisor in MQL5.** Native to MT5, but locks the user to
   MT5 and Windows before a broker is chosen.

## Left to the builder
File layout, CLI flag names, report format (console table plus a CSV of trades).

## Update: strategy chosen by search
At the user's request ("search and create the best one"), six BabyPips setups were
tested instead of fixing the trend-pullback rules in advance. They were tuned on 60%
of the history and judged on the rest. MACD + 200 EMA was the only one profitable on
both. The trend pullback lost money during tuning and was rejected. See README.md.
