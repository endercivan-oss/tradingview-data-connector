# BabyPips School of Pipsology: what the bot learned

> **Source:** notes the owner made from babypips.com/learn with Claude in
> Chrome (Claude Doc "School of Pipsology notları",
> https://claude.ai/artifact/3GK5Ae9X54X9h5HEg7tRR2). They cover the free
> course from Preschool to Undergraduate: about 150 lesson notes and 150
> "testable idea" lines (with repeats). babypips.com itself blocks automated
> reading, so this file is built from those notes, not from the site directly.
>
> An idea is adopted only if it passes the strict validation in
> `research/PLAYBOOK.md`. A lesson saying something works is a hypothesis,
> not proof.

Status for each idea:

- **in bot**: already used
- **lever**: testable now with `--change`
- **needs code**: needs a new optional setting first (backtest and live
  trader)
- **live**: a safety rule for the live trader only; tightening safety is
  always allowed
- **gap**: something the backtest doesn't model yet

## What the bot already does the BabyPips way

| Lesson rule | Where in the bot |
|---|---|
| Risk a fixed 1% per trade; mandatory stop on every trade | Default 1% risk, over 2% refused; every order carries a stop |
| Size the position from the stop distance (lot = $ risk ÷ (stop pips × pip value)) | `signal.position_units` |
| Stop 1.5–2 × ATR(14) | `stop_atr` 1.5 / 2.0 |
| Pip is 0.01 for JPY pairs, 0.0001 otherwise | `backtest.pip_size` |
| Signals only on closed candles | Backtest and live trader both use closed candles |
| Judge by expectancy, not win rate; at least 30 trades before going live | Profit factor and walk-forward R checks; needs 50+ unseen trades |
| Trade majors first (lowest cost) | EURUSD, GBPUSD, USDJPY, AUDUSD |
| MACD crossing its signal line, in the trend direction | `macd_trend` (MACD cross + 200 EMA) |
| Price above the 200 average means look for buys only | 200 EMA filter in `macd_trend` |
| Moving the stop to protect profit | v2: stop to break-even at +1R |

## Gaps the lessons point out in the backtest

- **Swap (overnight interest)** is not charged. The current strategy holds
  trades ~17 candles (about 3 days), so swap matters a little (**gap**).
- **Short trades exit at the ask.** The backtest charges the spread once on
  entry, which is roughly equivalent but not exact (**gap**, small).
- **Slippage:** record the real fill price in the live journal and compare
  it with the backtest assumption (**live**).

## Testable ideas, grouped

### Market regime: trend or range? (the most repeated lesson)

The lessons repeat this many times. Trend tools (MA, MACD) win in trends and
lose in ranges; oscillators (RSI, Stochastic) do the opposite. Decide the
regime first.

- **ADX filter:** only take trend signals when ADX > 25 (20 = range, 20–25
  grey zone) (**needs code**: `adx_min`). The ADX indicator already exists.
- **Choppiness Index:** CHOP < 38.2 means trending, > 61.8 means choppy;
  don't trend-trade when choppy (**needs code**: `chop_max`).
- **Regime switching:** in ranges run a range set (CHOP > 61.8, lower
  Bollinger band, Stochastic cross under 20, 1.5 ATR stop); in trends run a
  trend set (ADX > 25, above a rising 50 EMA, RSI back above 50, 1.5 ATR
  stop) (**needs code**, a bigger change).

### Trend direction

- **Higher-timeframe filter:** take 4h signals only in the daily trend's
  direction (**needs code**: `htf_trend`).
- **MA stack:** buy only when 10 > 20 > 50 SMA (**needs code**).
- **Swing structure:** uptrend = the last two highs and lows are rising
  (**needs code**).
- **200 SMA instead of 200 EMA:** SMA filters more false turns (**needs
  code**, small; the `trend` lever already changes the length).

### When to trade

- **Session filter:** only open trades in London and New York hours, or
  08:00–12:00 ET (**needs code**: `session`).
- **Avoid illiquid times:** no new trades 16:45–17:30 ET (daily rollover)
  (**needs code**).
- **News filter:** no new trades just before 08:30, 10:00 and 14:00 ET
  releases (**needs code**). A real economic calendar would be better.
- **Weekend gap risk:** close positions before the Friday close (**needs
  code**).

### Entries

- **RSI pullback:** in an uptrend (price > 200 EMA), RSI dips below 50 and
  closes back above it: buy (**needs code**; a new strategy to compare).
- **EMA pullback:** in an uptrend, price touches the 20 EMA and closes
  above it: buy, stop 1.5 ATR (**needs code**).
- **Fibonacci zone:** enter pullbacks in the 50–61.8% zone on a candle
  closing in the trend direction (**needs code**).
- **Candle confirmation:** hammer or engulfing at support, then a candle
  closing beyond the pattern (**needs code**).
- **Squeeze breakout:** Bollinger bandwidth at its 120-candle low (or the
  Bollinger bands inside Keltner): enter on the first close outside
  (**needs code**; a new strategy).
- **Osc exits, not entries:** code oscillator signals as "leaving" the
  extreme zone, not "entering" it (applies to `rsi_reversal`).

### Exits

- **Partial profits:** close 1/3 at 1R, 1/3 at 2R, let the rest run; or
  half at 50% of the target (**needs code**: `partial`).
- **Trailing stop:** PSAR or ATR trailing exit (**needs code**:
  `trail_atr`).
- **Break-even level:** other than 1.0R (**lever**: `breakeven_r`).
- **Time limit** (**lever**: `max_bars`). The trade memory suggests it
  will hurt, because long trades make most of the profit.

### Risk and account safety (live trader)

- **Drawdown breaker:** stop opening trades if equity falls X% from its
  start or peak (**live**).
- **Spread filter:** don't open if the spread is over 2× normal (**live**).
- **Margin check:** don't open if margin level after the trade would be
  under e.g. 500% (**live**).
- **Leverage cap:** keep total positions ÷ equity under e.g. 5:1
  (**live**).
- **Correlation:** EURUSD and GBPUSD move together, so two open trades
  there are close to double risk (**live** or **needs code**).

### Lower priority (complex or easy to over-fit)

Lower priority:

- divergence
- Elliott waves
- harmonic patterns (Gartley, AB=CD)
- chart patterns (double top, flags)
- Ichimoku
- pivot points (better on intraday charts)
- Heikin Ashi
- sentiment (retail positioning)
- data-surprise trading

## Ranked plan

### For the weekly research loop

Ranked by how often the lessons stress the idea, how well our trade memory
supports it, and how little it over-fits:

1. **ADX trend filter** (`adx_min` 20 or 25). This is the lesson repeated
   most often. MACD is a trend tool, and the strategy lost in 2 of its 6
   walk-forward periods, which looks like ranging markets.
2. **Choppiness filter** (`chop_max` 61.8). The same idea measured
   differently; test it after ADX, never together with it.
3. **Daily trend filter** (`htf_trend`).
4. **Session filter** (`session`: London + New York).
5. **Partial profit / trailing stop.** The longest quarter of trades made
   +23.5R, so the exit matters.
6. **Close before the weekend.**

### Safety work for the live trader

These need no experiment, because they only make the live bot safer:

- drawdown breaker
- spread filter
- margin check
- correlation cap
