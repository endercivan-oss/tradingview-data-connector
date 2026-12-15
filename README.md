# Forex strategy bot

A forex bot built from the classic setups taught in BabyPips School. It tests
each setup honestly on real prices and only recommends one that keeps working
on data it was never tuned on.

**Status: demo trading.** It can trade an OANDA practice (demo) account
automatically. Real-money trading is deliberately disabled in the code.

## Result of the search (EURUSD, GBPUSD, USDJPY, AUDUSD, 4-hour candles, Feb 2024 – Dec 2026)

Each strategy was tuned on the first 60% of the history and judged on the last
40%, which the tuning never saw. Costs (spread) included; risk 1% per trade.

| Strategy | Tuning data | Unseen data | Verdict |
|---|---|---|---|
| **MACD + 200 EMA trend** | +10.0R, PF 1.11 | **+14.0R, PF 1.23, max DD 12.5%** | **PASS** |
| Trend pullback (RSI) | −2.3R | +13.0R | fail (lost money while tuning) |
| Bollinger range | +35.0R | −8.0R | fail |
| Donchian breakout | +19.6R | −26.5R | fail |
| MA crossover | +26.6R | −28.0R | fail |
| RSI overbought/oversold | +36.0R | −82.0R | fail |

R = multiples of the amount risked; +14R at 1% risk ≈ +14% account growth.
PF = profit factor (gross profit / gross loss). DD = largest drop from a peak.

Note how the strategies that looked best on old data collapsed on new data.
That is why the bot judges on unseen data only.

**The winner, MACD + 200 EMA trend** (4-hour chart):
- Buy when the MACD line crosses above its signal line *below zero*, with price above the 200 EMA.
- Sell when it crosses below *above zero*, with price below the 200 EMA.
- Stop-loss 2 × ATR(14) from entry; take-profit 2 × the stop distance.
- Risk 1% of the balance per trade; one trade per pair at a time.

It stayed profitable across all nearby stop/target settings, with trend EMAs from
100 to 250, and at 3× normal spread. The edge is real but small: about 38% of
trades win, losing streaks of 6–8 trades are normal, and on the unseen data
AUDUSD and USDJPY lost slightly while EURUSD and GBPUSD made the profit.
**Past results do not guarantee future profit.**

## Strict validation (walk-forward, Monte Carlo, robustness)

`python -m fxbot validate` runs every strategy through eight checks. Walk-forward
re-tunes on the previous ~1 year and trades the next ~3 months, six times over;
only those unseen trades count. Monte Carlo resamples them 2,000 times.

| Strategy | Checks passed | Walk-forward | Monte Carlo: chance of loss |
|---|---|---|---|
| MACD + 200 EMA (v1) | **5/8** | +7.5R, 3/6 periods profitable | 39% |
| Trend pullback | 3/8 | +1.0R | 54% |
| Bollinger range | 3/8 | -9.0R | 71% |
| MA crossover | 1/8 | -26.1R | 91% |
| Donchian breakout | 1/8 | -22.2R | 82% |
| RSI reversal | 1/8 | -27.5R | 88% |

**No strategy is approved yet.** MACD trend is the best: profitable over the
walk-forward, profitable on every parameter setting and with double the spread.
But its profit factor (1.08) and 39% chance of a losing period are too weak for
real money. The trade command warns about this; demo trading is still useful
for learning.

Trade memory (`reports/trade_memory_<strategy>.csv`) records each trade's
MAE/MFE: how far it moved against and for us. For MACD trend, **31% of losing
trades were at least +1R in profit before turning into a loss.** That is the
first lead for improving it.

## Versions: one change at a time, each one proven

Every improvement is a new version in `fxbot/versions.json`, with the single
change it makes, the hypothesis behind it and its full validation. A change
becomes the current version only if it beats its parent on the same strict
validation: at least as many checks passed, more walk-forward profit, a profit
factor at least as high and no higher chance of loss. Rejected ideas are kept
with their numbers so they aren't retried.

| Version | Change | Checks | Walk-forward | Profit factor | Chance of loss | Status |
|---|---|---|---|---|---|---|
| v1 | MACD + 200 EMA as found by the search | 5/8 | +7.5R | 1.08 | 39% | superseded |
| **v2** | **move stop to entry once +1R in profit** | **7/8** | **+10.0R** | **1.14** | **30%** | **current** |
| v3 | v2 + only trade when ADX(14) ≥ 25 (BabyPips) | 8/8 | +9.0R | 1.37 | 18% | rejected: less total R |

**2026-12-15: these results are void.** The price data had a timezone bug
and fake weekend candles; see `research/LOG.md`. On clean data no strategy
passes validation (best: rsi_reversal 5/8; macd_trend 2/8). Six regime-filter
experiments also failed. The bot has **no approved strategy**: demo only.

v2's hypothesis came from trade memory: 31% of v1's losing trades had been +1R
in profit first. Caveat: that lead was found in the same history the
validation uses, so the demo account is v2's real test. v2 still isn't approved
for real money; it needs the chance of loss under 25%.

The demo trader uses the current version automatically, including moving the
stop to break-even on OANDA (and closing trades after `max_bars` candles if a
version uses a time limit).

## Live safety rules (demo trader)

Checked before every new order. They only make the bot more careful, so they
need no experiment:

- **Drawdown brake:** no new trades while NAV is more than 10% below its
  highest value (`reports/state.json`).
- **Spread filter:** no new trade when the spread is over 2× the pair's
  normal spread.
- **Correlation cap:** at most 2 open trades betting the same way on the US
  dollar.
- **Slippage:** every fill is logged against the signal price in
  `reports/journal.csv`.

## Weekly AI research loop

Every Saturday a scheduled cloud session runs one experiment, following
[`research/PLAYBOOK.md`](research/PLAYBOOK.md):

1. It reads `python -m fxbot research-brief`, which lists:
   - the current version
   - the checks it fails
   - what the trade memory shows
   - every experiment already tried
   - the settings it can change
2. It picks one hypothesis backed by that evidence.
3. It tests the hypothesis with `python -m fxbot experiment`, through the same
   strict gate.
4. It records the result in `fxbot/versions.json` and
   [`research/LOG.md`](research/LOG.md), accepted or not.
5. It opens a pull request for the owner to approve and sends a notification.

It can never touch live trading, the risk cap or the validation thresholds, and
it never merges its own work.

## Use

```bash
pip install -r requirements.txt
python -m fxbot search                    # re-run the strategy search
python -m fxbot validate                  # strict tests + trade memory
python -m fxbot research-brief            # what the research loop reads first
python -m fxbot versions                  # version history and current version
python -m fxbot experiment --change '{"breakeven_r": 1.5}' --hypothesis "why"
python -m fxbot backtest --pair EURUSD --trades trades.csv
python -m fxbot signal --balance 10000    # trade now? entry, stop, target, lot size
python -m fxbot download --pair EURUSD    # refresh candles (TWELVE_DATA_API_KEY in .env)
```

## Trade on an OANDA demo account

1. Open a free practice account at oanda.com (choose the demo / practice account).
2. In the OANDA hub, go to **Manage API Access** and generate a personal access token.
3. Copy `.env.example` to `.env` and fill in `OANDA_API_TOKEN` and `OANDA_ACCOUNT_ID`
   (practice account ids start with `101-`).
4. Check the connection, then watch a dry run before letting it place orders:

```bash
python -m fxbot account
python -m fxbot trade --dry-run      # logs what it would do, places nothing
python -m fxbot trade                # places demo orders; Ctrl+C to stop
```

The bot checks OANDA every 5 minutes. When a 4-hour candle closes with a signal,
it sends a market order with the stop-loss and take-profit already attached, so
the trade is protected even if your computer turns off afterwards. It needs to
keep running to catch new signals.

Safety rules built in:
- Practice server only; account ids that aren't practice accounts are refused.
- At most one open trade per pair. Risk above 2% per trade is refused.
- Signals older than 60 minutes are skipped, so a late start can't act on an old candle.
- USD accounts only (position sizing is in USD).
- Every decision is logged to `reports/journal.csv`.

OANDA's 4-hour candles start at different hours than the data used for the
backtest, so demo trades won't line up exactly with backtest trades. That's
one reason to run the demo for a while: it shows how the strategy does in practice.

## How the backtest stays honest

- Signals use closed candles only; entries fill at the next candle's open.
- Spread is paid on every entry.
- If a candle touches both stop and target, the stop counts.
- Gaps through the stop fill at the worse price.
- Tests (`python -m unittest discover -s tests`) check each of these.

## Next steps

1. Run it on the OANDA demo for at least a few months (enough for 30+ trades).
2. Compare the journal with the backtest: win rate around 35-40%, losses about 1% each.
3. Only if the demo holds up, consider real money, starting small.
