# BabyPips School of Pipsology: notes for the bot

> **Source:** written from Claude's general knowledge of the BabyPips School of
> Pipsology. babypips.com blocks automated reading (Cloudflare 403), so these
> notes were **not** copied from the live site and may differ from its current
> wording. Each idea is turned into something the bot can test. An idea is
> only adopted if it passes the strict validation (see PLAYBOOK.md).

Status for each idea:

- **in bot**: already used
- **lever**: testable now with `--change`
- **needs code**: needs a new optional setting first

## Preschool / Kindergarten: what forex is

- Currencies trade in pairs. A pip is the 4th decimal place (the 2nd for JPY
  pairs). A lot is the unit of size. Leverage multiplies both gains and losses.
- The market runs 24 hours, 5 days a week, in three sessions:
  - Tokyo/Sydney
  - London
  - New York
- Liquidity and movement are highest in the London–New York overlap.
- **For the bot:**
  - pip size and spread cost are already in the backtester (**in bot**).
  - A *session filter* (trade only on signals during London/NY hours) is a
    classic BabyPips idea (**needs code**: `session` setting).

## Grade 1–2: support, resistance and candlesticks

- Support and resistance are zones, not exact lines. Price often respects them
  several times. A broken resistance often becomes support.
- Trend lines and channels; trade in the trend's direction.
- Candlestick patterns:
  - doji (indecision)
  - hammer / shooting star (rejection)
  - engulfing (reversal)
  - They matter most *at* support/resistance.
- **For the bot:**
  - Donchian breakout (break of recent high/low) was tested in the search
    and rejected.
  - Idea: only take MACD signals whose candle is a bullish/bearish
    engulfing or hammer (**needs code**: `candle_confirm` setting).

## Grade 3: Fibonacci

- In a trend, pullbacks often stop near the 38.2%, 50% or 61.8% retracement
  of the last swing.
- Extensions (127.2%, 161.8%) are used as profit targets.
- **For the bot:** idea is to enter pullbacks only between the 38.2% and
  61.8% levels of the last swing (**needs code**).

## Grade 4: moving averages

- SMA vs EMA: the EMA reacts faster.
- Price above a long MA (e.g. 200) means uptrend bias. MA crossovers signal
  trend changes but lag and whipsaw in ranges.
- **For the bot:**
  - The 200 EMA trend filter is in the current strategy (**in bot**).
  - Its length is a lever: `trend` (e.g. 100, 150).
  - The plain MA crossover was tested and rejected.

## Grade 5: popular indicators

- Bollinger Bands: price near the bands in a range = possible reversal. A band
  squeeze (narrow bands) often comes before a breakout.
- MACD: line/signal crossovers show momentum shifts, but they lag.
- Parabolic SAR and Stochastic.
- RSI: above 70 overbought, below 30 oversold. Best in ranges; in strong
  trends it can stay overbought for a long time.
- ADX: above 25 means a trending market; below 20, a ranging one.
- Main lessons:
  - use leading indicators (oscillators) in ranges
  - use lagging indicators (MA, MACD) in trends
  - don't stack many indicators that say the same thing
- **For the bot:**
  - MACD + EMA is the current strategy (**in bot**). Bollinger range and RSI
    reversal were tested and rejected.
  - Idea: only take MACD trend signals when ADX > 20–25, so the bot doesn't
    trend-trade in ranges (**needs code**: `adx_min` setting; the ADX
    indicator already exists).

## Grade 6: oscillators and momentum

- Divergence:
  - Regular divergence (price makes a higher high, the oscillator does not)
    warns of a reversal.
  - Hidden divergence suggests the trend will continue.
- **For the bot:** divergence detection is complex and easy to over-fit. Low
  priority.

## Grade 7: important chart patterns

- Double top/bottom, head and shoulders, wedges, rectangles, triangles.
- A measured-move target equals the pattern's height.
- **For the bot:** hard to code robustly. Low priority.

## Grade 8: pivot points

- Daily pivot = (high + low + close) / 3 of the previous day, with S1/S2 and
  R1/R2 levels. They're used as intraday support/resistance and targets.
- **For the bot:** more useful on 1h charts than on 4h. Low priority.

## Grade 9: putting indicators together

- Use one tool per job:
  - trend
  - entry trigger
  - exit
- Confirm across timeframes: trade the lower timeframe in the direction of
  the higher one (e.g. a 4h entry only in the daily trend's direction).
- **For the bot:** idea is a daily-trend filter, where the daily close must
  be above/below its daily EMA (**needs code**: `htf_trend` setting).

## Grade 10–11: fundamentals and market sentiment

- Interest rates are the biggest driver. Higher expected rates strengthen a
  currency.
- Major news (NFP, CPI, central bank decisions) causes spikes and gaps.
- COT report: extreme positioning of speculators warns of reversals.
- Risk-on/risk-off: JPY and CHF are safe havens; AUD and NZD are risk
  currencies.
- **For the bot:** a news filter (no new trades in the hours around major
  releases) needs an economic calendar source (**needs code + data**).

## Grade 12: carry trade

- Earn the interest-rate difference by holding the higher-yielding currency.
- It works in calm markets and crashes in risk-off moves.
- **For the bot:** not relevant to a 4h technical strategy.

## Senior year: risk management (the most important part)

- **Risk 1–2% of the account per trade.** The bot enforces this: default 1%,
  over 2% refused (**in bot**).
- Size the position from the stop distance, not the other way round
  (**in bot**).
- **Stop placement:** beyond the market's normal noise. ATR multiples are a
  standard way to do this (**in bot**: `stop_atr` lever).
- **Reward:risk of at least 1:2.** A low win rate can still be profitable
  (the current version wins ~25% with 2R targets) (**in bot**: `rr` lever).
- **Drawdown:** after a 50% loss you need +100% to recover, so protect
  capital first. The Monte Carlo worst-5% drawdown check covers this
  (**in bot**).
- **Scaling and trade management:**
  - move the stop to break-even (**in bot**: v2, `breakeven_r`)
  - trailing stops (**needs code**: `trail_atr` setting)
  - partial profits (**needs code**)
- **Correlation:**
  - EURUSD and GBPUSD tend to move together, so two trades in them can
    double the real risk.
  - USDJPY often moves opposite to them.
  - (**needs code**: limit total open risk on correlated pairs.)
- **Trading plan and journal:** written rules, record every trade, review
  results. This is the version registry, the trade memory and the CSV
  journal (**in bot**).
- **Psychology:**
  - Don't revenge-trade, overtrade, or move stops further away.
  - Demo-trade until the system is consistent.
  - The bot follows rules mechanically, and this project requires an 8/8
    validation plus at least a month on demo before real money.

## Ideas ranked for the weekly research loop

Ranked by how well the current trade memory supports them and how little they
over-fit:

1. **ADX trend filter** (`adx_min`). The strategy is trend-following and lost
   in two of six folds, which is typical of trend systems in ranging
   markets. (needs code)
2. **Trailing stop** (`trail_atr`). The longest-held quarter of trades made
   +23.5R, so letting winners run seems to matter. (needs code)
3. **Higher-timeframe trend filter** (`htf_trend`). (needs code)
4. **Break-even level** other than 1.0R, e.g. 1.5. (lever, no code)
5. **Session filter** (`session`). (needs code)
6. **Correlation risk cap** for EURUSD and GBPUSD. (needs code; affects the
   live trader)
