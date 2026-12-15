"""Run the winning strategy on an OANDA practice account.

Each cycle, for every pair:
1. Fetch completed 4h candles from OANDA.
2. Skip if this candle was already handled, if it closed too long ago (a late
   start must not act on an old signal), or if the pair already has an open trade.
3. If a trade is open and the strategy uses break-even, move its stop to the
   entry price once the closed candles since entry show it reached
   ``breakeven_r`` R in profit (the same rule as the backtest). If the strategy
   has a time limit and the trade has been open for ``max_bars`` closed
   candles, close it at market.
4. Compute the signal on the last closed candle. If there is one, size it at
   ``risk_pct`` of the account balance and send a market order with the stop
   and target attached.

Safety rules (BabyPips risk management), checked before any new order:
- Drawdown brake: no new trades while the account's NAV is more than
  ``max_drawdown_pct`` below its highest NAV seen (kept in a state file).
- Spread filter: no new trade when the spread is above ``max_spread_mult``
  times the pair's normal spread.
- Correlation cap: at most ``max_same_usd`` open trades betting the same way
  on the US dollar (EURUSD long and GBPUSD long are both "short USD").
Fills are logged with their slippage against the signal candle's close.

Every decision is appended to a CSV journal.
"""

import csv
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

import pandas as pd

from .backtest import DEFAULT_SPREAD_PIPS, pip_size
from .oanda import OandaClient, to_instrument
from .signal import current_signal

TIMEFRAME_HOURS = {"1h": 1, "4h": 4, "1d": 24}


class Trader:
    def __init__(self, client: OandaClient, strategy: str, params: dict, pairs: List[str],
                 timeframe: str = "4h", risk_pct: float = 1.0, max_signal_age_min: int = 60,
                 dry_run: bool = False, journal: Optional[str] = "reports/journal.csv",
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc), log=print,
                 max_drawdown_pct: float = 10.0, max_spread_mult: float = 2.0, max_same_usd: int = 2,
                 state_file: Optional[str] = "reports/state.json"):
        if risk_pct > 2:
            raise ValueError("risk_pct above 2% is refused (BabyPips rule: risk 1-2% per trade)")
        self.client, self.strategy, self.params = client, strategy, params
        self.pairs = [p.upper() for p in pairs]
        self.timeframe, self.risk_pct = timeframe, risk_pct
        self.max_age = timedelta(minutes=max_signal_age_min)
        self.dry_run, self.journal, self.now, self.log = dry_run, journal, now, log
        self.last_seen: Dict[str, object] = {}
        self.max_dd, self.max_spread_mult, self.max_same_usd = max_drawdown_pct, max_spread_mult, max_same_usd
        self.state_file = state_file
        self.blocked: Optional[str] = None  # reason no new trades may open this cycle

    def run_once(self) -> List[dict]:
        account = self.client.account_summary()
        if account.get("currency") != "USD":
            raise RuntimeError(f"Account currency is {account.get('currency')}; sizing supports USD accounts")
        balance = float(account["balance"])
        self.blocked = self._drawdown_block(float(account.get("NAV", balance)))
        open_trades = {t["instrument"]: t for t in self.client.open_trades()}
        self.usd_side = self._usd_exposure(open_trades.values())
        events = [self._handle_pair(p, balance, open_trades) for p in self.pairs]
        return [e for e in events if e]

    def _drawdown_block(self, nav: float) -> Optional[str]:
        state = {}
        if self.state_file and os.path.exists(self.state_file):
            with open(self.state_file) as f:
                state = json.load(f)
        peak = max(state.get("peak_nav", nav), nav)
        if self.state_file:
            os.makedirs(os.path.dirname(self.state_file) or ".", exist_ok=True)
            with open(self.state_file, "w") as f:
                json.dump({"peak_nav": peak}, f)
        dd = (peak - nav) / peak * 100 if peak > 0 else 0.0
        if dd > self.max_dd:
            return f"drawdown brake: NAV {nav:,.2f} is {dd:.1f}% below peak {peak:,.2f} (limit {self.max_dd}%)"
        return None

    @staticmethod
    def _usd_sign(pair: str, direction: int) -> int:
        """+1 if the position gains when USD rises, -1 if it gains when USD falls."""
        return direction if pair.upper().startswith("USD") else -direction

    def _usd_exposure(self, trades) -> Dict[int, int]:
        side = {1: 0, -1: 0}
        for t in trades:
            units = float(t.get("currentUnits", 0))
            if units == 0:
                continue
            d = 1 if units > 0 else -1
            side[self._usd_sign(t["instrument"].replace("_", ""), d)] += 1
        return side

    def _entry_block(self, pair: str, direction: int) -> Optional[str]:
        if self.blocked:
            return self.blocked
        usd = self._usd_sign(pair, direction)
        if self.usd_side.get(usd, 0) >= self.max_same_usd:
            return (f"correlation cap: already {self.usd_side[usd]} open trades "
                    f"{'long' if usd > 0 else 'short'} USD (limit {self.max_same_usd})")
        normal = DEFAULT_SPREAD_PIPS.get(pair, 1.5)
        try:
            spread = self.client.spread(pair) / pip_size(pair)
        except Exception as exc:
            return f"spread check failed: {exc}"
        if spread > self.max_spread_mult * normal:
            return f"spread {spread:.1f} pips is over {self.max_spread_mult}x normal ({normal} pips)"
        return None

    def _manage_time_limit(self, pair: str, trade: dict, df) -> Optional[dict]:
        max_bars = self.params.get("max_bars")
        if max_bars is None:
            return None
        # The entry candle is the one that was forming when the trade opened.
        opened = pd.Timestamp(trade["openTime"]).floor("s")
        held = int((df.index > opened - timedelta(hours=TIMEFRAME_HOURS[self.timeframe])).sum())
        if held < max_bars:
            return None
        info = f"close trade {trade['id']} after {held} candles (limit {max_bars})"
        if self.dry_run:
            return self._record(pair, df.index[-1], "dry-run", info)
        try:
            fill = self.client.close_trade(trade["id"])
        except Exception as exc:
            return self._record(pair, df.index[-1], "error", f"{info}: {exc}")
        return self._record(pair, df.index[-1], "time-exit", f"{info} at {fill.get('price')}")

    def _manage_breakeven(self, pair: str, trade: dict, df) -> Optional[dict]:
        be = self.params.get("breakeven_r")
        stop_order = trade.get("stopLossOrder") or {}
        if be is None or "price" not in stop_order:
            return None
        entry, stop = float(trade["price"]), float(stop_order["price"])
        direction = 1 if float(trade["currentUnits"]) > 0 else -1
        risk = direction * (entry - stop)
        if risk <= 0:
            return None  # stop already at or beyond entry
        since = df[df.index >= pd.Timestamp(trade["openTime"]).floor("s")]
        if since.empty:
            return None
        best = since["high"].max() - entry if direction == 1 else entry - since["low"].min()
        if best < be * risk:
            return None
        info = f"move stop {stop:.5f} -> {entry:.5f} (trade reached {best / risk:.1f}R)"
        if self.dry_run:
            return self._record(pair, df.index[-1], "dry-run", info)
        try:
            self.client.set_stop(trade["id"], pair, entry)
        except Exception as exc:
            return self._record(pair, df.index[-1], "error", f"{info}: {exc}")
        return self._record(pair, df.index[-1], "breakeven", info)

    def _handle_pair(self, pair: str, balance: float, open_trades) -> Optional[dict]:
        df = self.client.candles(pair, self.timeframe)
        if df.empty:
            return self._record(pair, None, "skip", "no candles")
        bar = df.index[-1]
        if self.last_seen.get(pair) == bar:
            return None  # already handled this candle
        self.last_seen[pair] = bar
        trade = open_trades.get(to_instrument(pair))
        if trade is not None:
            return (self._manage_time_limit(pair, trade, df) or self._manage_breakeven(pair, trade, df)
                    or self._record(pair, bar, "skip", "trade already open"))
        closed_at = bar + timedelta(hours=TIMEFRAME_HOURS[self.timeframe])
        if self.now() - closed_at > self.max_age:
            return self._record(pair, bar, "skip", f"candle closed at {closed_at:%H:%M} UTC, too long ago")

        sig = current_signal(df, pair, self.strategy, self.params, balance, self.risk_pct)
        if sig.direction == 0:
            return self._record(pair, bar, "none", "no signal")
        units = int(round(sig.units)) * sig.direction
        info = f"{'BUY' if units > 0 else 'SELL'} {abs(units)} stop {sig.stop:.5f} target {sig.target:.5f}"
        block = self._entry_block(pair, sig.direction)
        if block:
            return self._record(pair, bar, "blocked", f"{info}: {block}")
        if self.dry_run:
            return self._record(pair, bar, "dry-run", info)
        try:
            fill = self.client.market_order(pair, units, sig.stop, sig.target)
        except Exception as exc:  # keep going with the other pairs
            return self._record(pair, bar, "error", f"{info}: {exc}")
        self.usd_side[self._usd_sign(pair, sig.direction)] += 1
        price = fill.get("price")
        slip = ""
        if price is not None:
            pips = sig.direction * (float(price) - sig.entry) / pip_size(pair)
            slip = f", slippage {pips:+.1f} pips vs signal close"
        return self._record(pair, bar, "order", f"{info} filled at {price}{slip}")

    def _record(self, pair, bar, action, detail) -> dict:
        event = {"time": self.now().isoformat(timespec="seconds"), "pair": pair,
                 "candle": str(bar) if bar is not None else "", "action": action, "detail": detail}
        self.log(f"[{event['time']}] {pair:<7} {action:<8} {detail}")
        if self.journal:
            os.makedirs(os.path.dirname(self.journal) or ".", exist_ok=True)
            new = not os.path.exists(self.journal)
            with open(self.journal, "a", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(event))
                if new:
                    w.writeheader()
                w.writerow(event)
        return event

    def run_forever(self, poll_seconds: int = 300) -> None:
        self.log(f"Trading {', '.join(self.pairs)} on OANDA practice, {self.timeframe} candles, "
                 f"risk {self.risk_pct}% per trade{' (DRY RUN)' if self.dry_run else ''}. Ctrl+C to stop.")
        while True:
            try:
                self.run_once()
            except Exception as exc:
                self.log(f"cycle failed, will retry: {exc}")
            time.sleep(poll_seconds)
