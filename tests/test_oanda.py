"""OANDA demo trading tests against a fake OANDA server (no network)."""

import json
import os
import sys
import unittest
from datetime import timedelta
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fxbot.backtest import load_csv  # noqa: E402
from fxbot.oanda import OandaClient, OandaError  # noqa: E402
from fxbot.strategies import macd_trend  # noqa: E402
from fxbot.trader import Trader  # noqa: E402

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
PARAMS = {"stop_atr": 2.0, "rr": 2.0}
ACCOUNT = "101-001-1234567-001"


def eurusd_ending_on_signal():
    """Real EURUSD candles cut so the last one carries a MACD signal."""
    df = load_csv(os.path.join(DATA, "EURUSD_4h.csv"))
    df.index = df.index.tz_localize("UTC")
    sig = macd_trend(df)
    i = int(sig.to_numpy().nonzero()[0][-1])
    return df.iloc[i - 499:i + 1], int(sig.iloc[i])


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


class FakeOanda:
    """Mimics the v20 endpoints the bot uses and records requests."""

    def __init__(self, candles, currency="USD", balance="10000.0", open_trades=(), cancel=None,
                 spread=0.00010, nav=None):
        self.headers = {}
        self.calls = []
        self.orders = []
        self.candles_df, self.currency, self.balance = candles, currency, balance
        self.trades, self.cancel = list(open_trades), cancel
        self.stop_updates = []
        self.closed = []
        self.spread_px, self.nav = spread, nav

    def request(self, method, url, timeout=None, params=None, json=None):
        self.calls.append((method, url))
        path = urlparse(url).path
        assert url.startswith("https://api-fxpractice.oanda.com/v3/"), url
        if path.endswith("/v3/accounts"):
            return Resp(200, {"accounts": [{"id": ACCOUNT}]})
        if path.endswith("/summary"):
            acct = {"balance": self.balance, "currency": self.currency, "openTradeCount": 0}
            if self.nav is not None:
                acct["NAV"] = self.nav
            return Resp(200, {"account": acct})
        if path.endswith("/pricing"):
            return Resp(200, {"prices": [{"bids": [{"price": "1.10000"}],
                                          "asks": [{"price": f"{1.1 + self.spread_px:.5f}"}]}]})
        if path.endswith("/openTrades"):
            return Resp(200, {"trades": self.trades})
        if "/candles" in path:
            rows = [{"complete": True, "time": t.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"),
                     "mid": {"o": str(r.open), "h": str(r.high), "l": str(r.low), "c": str(r.close)}}
                    for t, r in self.candles_df.iterrows()]
            rows.append({"complete": False, "time": "2099-01-01T00:00:00.000000000Z",
                         "mid": {"o": "9", "h": "9", "l": "9", "c": "9"}})  # still forming
            return Resp(200, {"candles": rows})
        if path.endswith("/close") and method == "PUT":
            self.closed.append(path)
            return Resp(200, {"orderFillTransaction": {"price": "1.10500"}})
        if path.endswith("/orders") and method == "PUT":
            self.stop_updates.append((path, json))
            return Resp(200, {"stopLossOrderTransaction": {"price": json["stopLoss"]["price"]}})
        if path.endswith("/orders") and method == "POST":
            self.orders.append(json)
            if self.cancel:
                return Resp(201, {"orderCancelTransaction": {"reason": self.cancel}})
            return Resp(201, {"orderFillTransaction": {"price": "1.10000"}})
        return Resp(404, {"errorMessage": "unknown endpoint"})


def make(fake, **kw):
    client = OandaClient("tok", ACCOUNT, session=fake)
    last = fake.candles_df.index[-1]
    kw.setdefault("now", lambda: last + timedelta(hours=4, minutes=5))
    kw.setdefault("state_file", None)
    return Trader(client, "macd_trend", PARAMS, ["EURUSD"], journal=None, log=lambda *_: None, **kw)


class TestOandaTrader(unittest.TestCase):
    def setUp(self):
        self.candles, self.direction = eurusd_ending_on_signal()

    def test_places_order_with_stop_and_target(self):
        fake = FakeOanda(self.candles)
        events = make(fake).run_once()
        self.assertEqual(events[0]["action"], "order")
        order = fake.orders[0]["order"]
        units = int(order["units"])
        self.assertEqual(order["instrument"], "EUR_USD")
        self.assertEqual(order["type"], "MARKET")
        self.assertEqual(units > 0, self.direction == 1)
        stop = float(order["stopLossOnFill"]["price"])
        target = float(order["takeProfitOnFill"]["price"])
        entry = float(self.candles["close"].iloc[-1])
        # Losing at the stop costs 1% of 10,000; the target is 2x the stop distance.
        self.assertAlmostEqual(abs(units) * abs(entry - stop), 100, delta=0.5)
        self.assertAlmostEqual(abs(target - entry), 2 * abs(entry - stop), places=4)
        self.assertEqual(fake.calls[0][1].split("v3")[1], f"/accounts/{ACCOUNT}/summary")
        self.assertEqual(fake.headers["Authorization"], "Bearer tok")

    def test_forming_candle_is_ignored(self):
        client = OandaClient("tok", ACCOUNT, session=FakeOanda(self.candles))
        df = client.candles("EURUSD")
        self.assertEqual(len(df), len(self.candles))
        self.assertLess(df.index[-1].year, 2099)

    def test_same_candle_handled_once(self):
        fake = FakeOanda(self.candles)
        trader = make(fake)
        trader.run_once()
        self.assertEqual(trader.run_once(), [])
        self.assertEqual(len(fake.orders), 1)

    def test_skips_when_trade_open(self):
        fake = FakeOanda(self.candles, open_trades=[{"instrument": "EUR_USD"}])
        self.assertEqual(make(fake).run_once()[0]["action"], "skip")
        self.assertEqual(fake.orders, [])

    def test_skips_stale_signal(self):
        fake = FakeOanda(self.candles)
        last = self.candles.index[-1]
        events = make(fake, now=lambda: last + timedelta(hours=7)).run_once()
        self.assertEqual(events[0]["action"], "skip")
        self.assertEqual(fake.orders, [])

    def test_dry_run_places_nothing(self):
        fake = FakeOanda(self.candles)
        self.assertEqual(make(fake, dry_run=True).run_once()[0]["action"], "dry-run")
        self.assertEqual(fake.orders, [])

    def test_cancelled_order_is_logged_not_raised(self):
        fake = FakeOanda(self.candles, cancel="INSUFFICIENT_MARGIN")
        event = make(fake).run_once()[0]
        self.assertEqual(event["action"], "error")
        self.assertIn("INSUFFICIENT_MARGIN", event["detail"])

    def test_non_usd_account_refused(self):
        with self.assertRaises(RuntimeError):
            make(FakeOanda(self.candles, currency="EUR")).run_once()


class TestLiveSafety(unittest.TestCase):
    def setUp(self):
        self.candles, self.direction = eurusd_ending_on_signal()

    def test_order_logs_slippage(self):
        fake = FakeOanda(self.candles)
        event = make(fake).run_once()[0]
        self.assertEqual(event["action"], "order")
        self.assertIn("slippage", event["detail"])

    def test_wide_spread_blocks_entry(self):
        fake = FakeOanda(self.candles, spread=0.00030)  # 3 pips vs 1 pip normal
        event = make(fake).run_once()[0]
        self.assertEqual(event["action"], "blocked")
        self.assertIn("spread", event["detail"])
        self.assertEqual(fake.orders, [])

    def test_drawdown_brake(self):
        import json, os, tempfile
        state = os.path.join(tempfile.mkdtemp(), "state.json")
        with open(state, "w") as f:
            json.dump({"peak_nav": 12000.0}, f)
        fake = FakeOanda(self.candles, nav="10000.0")  # 16.7% below peak
        event = make(fake, state_file=state).run_once()[0]
        self.assertEqual(event["action"], "blocked")
        self.assertIn("drawdown", event["detail"])
        self.assertEqual(fake.orders, [])

    def test_peak_nav_is_remembered(self):
        import json, os, tempfile
        state = os.path.join(tempfile.mkdtemp(), "state.json")
        make(FakeOanda(self.candles, nav="10500.0"), state_file=state).run_once()
        self.assertEqual(json.load(open(state))["peak_nav"], 10500.0)

    def test_correlation_cap(self):
        # Two open trades already bet the same way on USD as the new EURUSD signal.
        same = "1000" if self.direction == 1 else "-1000"
        trades = [{"id": str(i), "instrument": inst, "price": "1.0", "currentUnits": same,
                   "openTime": "2020-01-01T00:00:00.000000000Z"} for i, inst in enumerate(("GBP_USD", "AUD_USD"))]
        fake = FakeOanda(self.candles, open_trades=trades)
        event = make(fake).run_once()[0]
        self.assertEqual(event["action"], "blocked")
        self.assertIn("correlation", event["detail"])


class TestBreakevenLive(unittest.TestCase):
    def setUp(self):
        self.candles, _ = eurusd_ending_on_signal()
        since = self.candles.iloc[-10:]
        self.open_time = since.index[0]
        self.entry = float(since["low"].min())         # long trade: every later high is in profit
        self.best = float(since["high"].max()) - self.entry

    def trade(self, risk):
        return {"id": "42", "instrument": "EUR_USD", "price": str(self.entry), "currentUnits": "1000",
                "openTime": self.open_time.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"),
                "stopLossOrder": {"price": str(self.entry - risk)}}

    def test_moves_stop_to_entry_after_1r(self):
        fake = FakeOanda(self.candles, open_trades=[self.trade(self.best / 2)])
        trader = make(fake)
        trader.params = {**PARAMS, "breakeven_r": 1.0}
        event = trader.run_once()[0]
        self.assertEqual(event["action"], "breakeven")
        path, body = fake.stop_updates[0]
        self.assertTrue(path.endswith("/trades/42/orders"))
        self.assertAlmostEqual(float(body["stopLoss"]["price"]), self.entry, places=5)
        self.assertEqual(fake.orders, [])

    def test_no_move_before_1r(self):
        fake = FakeOanda(self.candles, open_trades=[self.trade(self.best * 2)])
        trader = make(fake)
        trader.params = {**PARAMS, "breakeven_r": 1.0}
        self.assertEqual(trader.run_once()[0]["action"], "skip")
        self.assertEqual(fake.stop_updates, [])

    def test_no_move_without_breakeven_setting(self):
        fake = FakeOanda(self.candles, open_trades=[self.trade(self.best / 2)])
        self.assertEqual(make(fake).run_once()[0]["action"], "skip")
        self.assertEqual(fake.stop_updates, [])

    def test_time_limit_closes_old_trade(self):
        # The trade opened during candle -10, so 10 candles have closed since.
        fake = FakeOanda(self.candles, open_trades=[self.trade(self.best * 2)])
        trader = make(fake)
        trader.params = {**PARAMS, "max_bars": 10}
        event = trader.run_once()[0]
        self.assertEqual(event["action"], "time-exit")
        self.assertTrue(fake.closed[0].endswith("/trades/42/close"))

    def test_time_limit_not_reached(self):
        fake = FakeOanda(self.candles, open_trades=[self.trade(self.best * 2)])
        trader = make(fake)
        trader.params = {**PARAMS, "max_bars": 11}
        self.assertEqual(trader.run_once()[0]["action"], "skip")
        self.assertEqual(fake.closed, [])


class TestSafety(unittest.TestCase):
    def test_live_account_refused(self):
        with self.assertRaises(OandaError):
            OandaClient("tok", "001-001-1234567-001")

    def test_account_id_found_from_token(self):
        client = OandaClient("tok", session=FakeOanda(None))
        self.assertEqual(client.account_id, ACCOUNT)

    def test_missing_credentials(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("OANDA_")}
        from unittest import mock
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OandaError):
                OandaClient()

    def test_risk_above_2pct_refused(self):
        client = OandaClient("tok", ACCOUNT, session=FakeOanda(None))
        with self.assertRaises(ValueError):
            Trader(client, "macd_trend", PARAMS, ["EURUSD"], risk_pct=5)


if __name__ == "__main__":
    unittest.main()
