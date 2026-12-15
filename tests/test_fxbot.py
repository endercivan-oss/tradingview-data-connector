"""Tests for the forex bot. They focus on the backtester never flattering results."""

import os
import sys
import unittest
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fxbot import indicators as ind  # noqa: E402
from fxbot.backtest import run_backtest  # noqa: E402
from fxbot.data import parse_response, to_api_symbol  # noqa: E402
from fxbot.search import load_pairs, search  # noqa: E402
from fxbot.signal import current_signal, position_units  # noqa: E402
from fxbot.strategies import STRATEGIES  # noqa: E402

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def candles(rows):
    """rows: list of (open, high, low, close)."""
    idx = pd.date_range("2025-01-01", periods=len(rows), freq="4h")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx, dtype=float)


def flat(n, price=1.0, rng=0.001):
    return [(price, price + rng, price - rng, price)] * n


class TestIndicators(unittest.TestCase):
    def test_rsi_extremes(self):
        up = pd.Series(np.arange(1, 40, dtype=float))
        self.assertAlmostEqual(ind.rsi(up).iloc[-1], 100.0)
        self.assertAlmostEqual(ind.rsi(-up).iloc[-1], 0.0)

    def test_atr_of_constant_range(self):
        df = candles(flat(40, rng=0.002))
        self.assertAlmostEqual(ind.atr(df).iloc[-1], 0.004, places=9)

    def test_indicators_do_not_look_ahead(self):
        df = load_pairs(DATA)["EURUSD"]
        for name, fn in STRATEGIES.items():
            full = fn(df)
            part = fn(df.iloc[:3000])
            pd.testing.assert_series_equal(full.iloc[:3000], part, check_names=False, obj=name)


class TestBacktest(unittest.TestCase):
    def _run(self, rows, signal_at, direction=1, **kw):
        df = candles(rows)
        sig = pd.Series(0, index=df.index)
        sig.iloc[signal_at] = direction
        kw.setdefault("spread_pips", 0)
        return run_backtest(df, sig, "EURUSD", **kw)

    def test_enters_next_open_and_hits_target(self):
        rows = flat(20) + [(1.0, 1.001, 0.999, 1.0), (1.0, 1.01, 0.999, 1.009)]
        res = self._run(rows, 19, stop_atr=1.0, rr=2.0)  # ATR = 0.002
        t = res.trades[0]
        self.assertEqual(t.entry_time, pd.Timestamp("2025-01-01") + pd.Timedelta(hours=4 * 20))
        self.assertAlmostEqual(t.entry, 1.0)
        self.assertEqual(t.reason, "target")
        self.assertAlmostEqual(t.r, 2.0)

    def test_stop_first_when_both_touched(self):
        rows = flat(21) + [(1.0, 1.02, 0.98, 1.0)]
        res = self._run(rows, 19, stop_atr=1.0, rr=2.0)
        self.assertEqual(res.trades[0].reason, "stop")
        self.assertAlmostEqual(res.trades[0].r, -1.0)

    def test_gap_through_stop_loses_more_than_1r(self):
        rows = flat(21) + [(0.99, 0.991, 0.98, 0.985)]
        res = self._run(rows, 19, stop_atr=1.0, rr=2.0)
        self.assertEqual(res.trades[0].reason, "stop (gap)")
        self.assertAlmostEqual(res.trades[0].r, -5.0)

    def test_spread_is_charged(self):
        rows = flat(20) + [(1.0, 1.001, 0.999, 1.0), (1.0, 1.01, 0.999, 1.009)]
        res = self._run(rows, 19, stop_atr=1.0, rr=2.0, spread_pips=2)
        self.assertAlmostEqual(res.trades[0].entry, 1.0002)

    def test_short_trade(self):
        rows = flat(20) + [(1.0, 1.001, 0.999, 1.0), (1.0, 1.001, 0.99, 0.991)]
        res = self._run(rows, 19, direction=-1, stop_atr=1.0, rr=2.0)
        self.assertEqual(res.trades[0].reason, "target")
        self.assertAlmostEqual(res.trades[0].r, 2.0)

    def test_signal_on_last_bar_does_not_trade(self):
        res = self._run(flat(25), 24)
        self.assertEqual(res.trades, [])


class TestSearchAndSignal(unittest.TestCase):
    def test_search_on_real_data_ranks_all_strategies(self):
        results = search(load_pairs(DATA))
        self.assertEqual(len(results), len(STRATEGIES))
        self.assertTrue(all("stop_atr" in c.params for c in results))

    def test_position_size(self):
        self.assertAlmostEqual(position_units("EURUSD", 1.08, 0.005, 100), 20_000)
        self.assertAlmostEqual(position_units("USDJPY", 150.0, 0.75, 100), 20_000)
        with self.assertRaises(ValueError):
            position_units("EURGBP", 0.85, 0.005, 100)

    def test_current_signal(self):
        df = load_pairs(DATA)["EURUSD"]
        s = current_signal(df, "EURUSD", "macd_trend", {"stop_atr": 2.0, "rr": 2.0})
        self.assertIn(s.direction, (-1, 0, 1))
        self.assertIn("EURUSD", s.describe())


class TestData(unittest.TestCase):
    def test_parse(self):
        body = {"values": [{"datetime": "2025-01-02 04:00:00", "open": "1", "high": "2", "low": "0.5", "close": "1.5"},
                           {"datetime": "2025-01-02 00:00:00", "open": "1", "high": "2", "low": "0.5", "close": "1"}]}
        df = parse_response(body)
        self.assertEqual(list(df["close"]), [1.0, 1.5])
        self.assertEqual(to_api_symbol("eurusd"), "EUR/USD")

    def test_error(self):
        with self.assertRaises(RuntimeError):
            parse_response({"status": "error", "message": "bad key"})




class TestValidation(unittest.TestCase):
    def test_trade_memory_target_and_stop(self):
        from fxbot.backtest import run_backtest
        win_rows = flat(20) + [(1.0, 1.001, 0.9995, 1.0), (1.0, 1.01, 0.999, 1.009)]
        df = candles(win_rows)
        sig = pd.Series(0, index=df.index); sig.iloc[19] = 1
        t = run_backtest(df, sig, "EURUSD", 1.0, 2.0, spread_pips=0).trades[0]
        self.assertAlmostEqual(t.mfe_r, 2.0)
        self.assertAlmostEqual(t.mae_r, 0.5)  # low of 0.999 is 0.001 below entry; risk 0.002
        self.assertEqual(t.bars_held, 2)
        lose_rows = flat(20) + [(1.0, 1.0016, 0.9995, 1.0), (1.0, 1.001, 0.99, 0.99)]
        df = candles(lose_rows)
        t = run_backtest(df, sig.reindex(df.index).fillna(0), "EURUSD", 1.0, 2.0, spread_pips=0).trades[0]
        self.assertAlmostEqual(t.mae_r, 1.0)
        self.assertAlmostEqual(t.mfe_r, 0.8)

    def test_monte_carlo(self):
        from fxbot.validate import monte_carlo
        always_win = monte_carlo(np.array([1.0] * 50))
        self.assertEqual(always_win["loss_prob"], 0.0)
        self.assertAlmostEqual(always_win["p95_dd"], 0.0)
        always_lose = monte_carlo(np.array([-1.0] * 50))
        self.assertEqual(always_lose["loss_prob"], 1.0)
        self.assertGreater(always_lose["p95_dd"], 39)

    def test_walk_forward_uses_only_unseen_trades(self):
        from fxbot.validate import walk_forward
        pairs = load_pairs(DATA)
        folds, trades, _ = walk_forward("macd_trend", pairs)
        n = min(len(df) for df in pairs.values())
        self.assertEqual(len(folds), (n - 2000) // 500)
        for p, df in pairs.items():
            first_test = df.index[2000]
            self.assertTrue(all(t.entry_time >= first_test for t in trades if t.pair == p))

    def test_validate_reports_all_checks(self):
        from fxbot.validate import validate
        v = validate("macd_trend", load_pairs(DATA))
        self.assertEqual(len(v.checks), 8)
        self.assertEqual(v.approved, all(c.passed for c in v.checks))


class TestBreakevenAndVersions(unittest.TestCase):
    def test_breakeven_turns_loss_into_zero(self):
        from fxbot.backtest import run_backtest
        # entry 1.0, risk 0.002; bar 21 reaches +1R (1.002); bar 22 falls through entry and the old stop.
        rows = flat(20) + [(1.0, 1.0010, 0.9995, 1.0), (1.0, 1.0021, 0.9995, 1.0015), (1.0015, 1.0016, 0.99, 0.99)]
        df = candles(rows)
        sig = pd.Series(0, index=df.index); sig.iloc[19] = 1
        plain = run_backtest(df, sig, "EURUSD", 1.0, 2.0, spread_pips=0).trades[0]
        be = run_backtest(df, sig, "EURUSD", 1.0, 2.0, spread_pips=0, breakeven_r=1.0).trades[0]
        self.assertAlmostEqual(plain.r, -1.0)
        self.assertAlmostEqual(be.r, 0.0)
        self.assertEqual(be.reason, "breakeven")

    def test_breakeven_not_applied_within_same_candle(self):
        from fxbot.backtest import run_backtest
        # The candle that reaches +1R also dips below entry: the stop must not have moved yet.
        rows = flat(20) + [(1.0, 1.0010, 0.9995, 1.0), (1.0, 1.0021, 0.9990, 1.0)]
        df = candles(rows)
        sig = pd.Series(0, index=df.index); sig.iloc[19] = 1
        self.assertEqual(run_backtest(df, sig, "EURUSD", 1.0, 2.0, spread_pips=0, breakeven_r=1.0).trades, [])

    def test_time_limit_closes_at_candle_close(self):
        from fxbot.backtest import run_backtest
        # Entry at bar 20's open (1.0); price drifts up but never reaches stop or target.
        rows = flat(20) + [(1.0, 1.0005, 0.9995, 1.0002), (1.0002, 1.0006, 0.9998, 1.0004),
                           (1.0004, 1.0008, 1.0000, 1.0006), (1.0006, 1.0009, 1.0001, 1.0007)]
        df = candles(rows)
        sig = pd.Series(0, index=df.index); sig.iloc[19] = 1
        t = run_backtest(df, sig, "EURUSD", 1.0, 2.0, spread_pips=0, max_bars=3).trades[0]
        self.assertEqual(t.reason, "time")
        self.assertEqual(t.bars_held, 3)
        self.assertEqual(t.exit_time, df.index[22])
        self.assertGreater(t.r, 0)

    def test_version_gate(self):
        from fxbot.versions import better
        base = {"score": 5, "walk_forward_r": 7.5, "profit_factor": 1.08, "mc_loss_prob": 0.39}
        self.assertTrue(better({"score": 7, "walk_forward_r": 10, "profit_factor": 1.14, "mc_loss_prob": 0.30}, base)[0])
        ok, why = better({"score": 6, "walk_forward_r": 12, "profit_factor": 1.2, "mc_loss_prob": 0.45}, base)
        self.assertFalse(ok)
        self.assertIn("chance of loss", why)

    def test_experiment_recorded_and_not_repeated(self):
        import tempfile
        from fxbot import versions
        pairs = load_pairs(DATA)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "v.json")
            versions.init("macd_trend", pairs, path)
            e = versions.experiment({"breakeven_r": 1.0}, "test", pairs, path)
            self.assertEqual(e["id"], "v2")
            self.assertIn(e["status"], ("current", "rejected"))
            with self.assertRaises(RuntimeError):
                versions.experiment({"breakeven_r": 1.0}, "again", pairs, path)


class TestDataCleaning(unittest.TestCase):
    def test_drops_weekend_candles(self):
        from fxbot.data import drop_closed_market
        idx = pd.date_range("2026-12-11 16:00", "2026-12-14 04:00", freq="4h")  # Fri 16:00 .. Mon 04:00 UTC
        df = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0}, index=idx)
        kept = drop_closed_market(df).index
        self.assertIn(pd.Timestamp("2026-12-11 20:00"), kept)   # Friday's last candle
        self.assertIn(pd.Timestamp("2026-12-13 20:00"), kept)   # Sunday's open
        self.assertFalse((kept.dayofweek == 5).any())
        self.assertNotIn(pd.Timestamp("2026-12-13 16:00"), kept)

    def test_repo_data_is_utc_and_has_no_closed_market_candles(self):
        import os
        from fxbot.backtest import load_csv
        from fxbot.data import drop_closed_market
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for pair in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
            df = load_csv(os.path.join(root, "data", f"{pair}_4h.csv"))
            self.assertEqual(len(drop_closed_market(df)), len(df), pair)


class TestAdxFilter(unittest.TestCase):
    def test_adx_min_only_removes_signals(self):
        import os
        from fxbot import indicators as ind
        from fxbot.backtest import load_csv
        from fxbot.strategies import STRATEGIES
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        df = load_csv(os.path.join(root, "data", "EURUSD_4h.csv"))
        plain = STRATEGIES["macd_trend"](df)
        filtered = STRATEGIES["macd_trend"](df, adx_min=25)
        adx = ind.adx(df)
        self.assertTrue(((filtered == plain) | (filtered == 0)).all())
        self.assertTrue((adx[filtered != 0] >= 25).all())
        self.assertTrue((filtered[(plain != 0) & (adx >= 25)] != 0).all())
        self.assertLess((filtered != 0).sum(), (plain != 0).sum())


class TestChop(unittest.TestCase):
    def test_trend_is_low_range_is_high(self):
        from fxbot.indicators import chop
        n = 60
        up = candles([(1 + i * 0.001, 1 + i * 0.001 + 0.0005, 1 + i * 0.001 - 0.0005, 1 + i * 0.001 + 0.0004)
                      for i in range(n)])
        zig = candles([(1.0, 1.001, 0.999, 1.0008 if i % 2 else 0.9992) for i in range(n)])
        self.assertLess(chop(up).iloc[-1], 38.2)
        self.assertGreater(chop(zig).iloc[-1], 61.8)

    def test_chop_min_filters_signals(self):
        import os
        from fxbot.backtest import load_csv
        from fxbot.indicators import chop
        from fxbot.strategies import STRATEGIES
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        df = load_csv(os.path.join(root, "data", "EURUSD_4h.csv"))
        plain = STRATEGIES["rsi_reversal"](df)
        f = STRATEGIES["rsi_reversal"](df, chop_min=61.8)
        self.assertTrue((chop(df)[f != 0] >= 61.8).all())
        self.assertTrue(((f == plain) | (f == 0)).all())


class TestResearchBrief(unittest.TestCase):
    def test_brief_lists_version_memory_and_levers(self):
        import os
        from fxbot import versions
        from fxbot.research import LEVERS, brief
        from fxbot.search import load_pairs
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        reg = versions.load(os.path.join(root, "research", "versions-before-data-fix.json"))
        text = brief(load_pairs(os.path.join(root, "data"), "4h"), reg)
        self.assertIn("Current version:", text)
        self.assertIn("Trade memory", text)
        for lever in LEVERS:
            self.assertIn(lever, text)

    def test_brief_without_registry(self):
        from fxbot.research import brief
        self.assertIn("--init", brief({}, {"current": None, "versions": []}))


if __name__ == "__main__":
    unittest.main()
