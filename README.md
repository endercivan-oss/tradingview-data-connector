# Forex strategy bot

A forex bot built from the classic setups taught in BabyPips School. It tests
each setup honestly on real prices and only recommends one that keeps working
on data it was never tuned on.

**Status: testing phase.** It finds trades and sizes them, but doesn't place
orders. Live trading comes after a broker is chosen and a demo account confirms
the results.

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

## Use

```bash
pip install -r requirements.txt
python -m fxbot search                    # re-run the strategy search
python -m fxbot backtest --pair EURUSD --trades trades.csv
python -m fxbot signal --balance 10000    # trade now? entry, stop, target, lot size
python -m fxbot download --pair EURUSD    # refresh candles (TWELVE_DATA_API_KEY in .env)
```

## How the backtest stays honest

- Signals use closed candles only; entries fill at the next candle's open.
- Spread is paid on every entry.
- If a candle touches both stop and target, the stop counts.
- Gaps through the stop fill at the worse price.
- Tests (`python -m unittest discover -s tests`) check each of these.

## Next steps

1. Download fresh data and watch the signals for a few weeks.
2. Pick a broker (OANDA is the simplest to connect) and run it on a demo account.
3. Only then, real money, starting small.
