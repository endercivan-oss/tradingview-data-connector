"""Tests for the TradingView connector. No network access is needed."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tradingview_connector import (  # noqa: E402
    AuthenticationError,
    TradingViewAuth,
    TradingViewConnector,
    TradingViewError,
)
from tradingview_connector import protocol  # noqa: E402
from tradingview_connector.utils import (  # noqa: E402
    normalize_symbol,
    parse_timeframe,
    to_tv_interval,
    validate_symbol,
)


def call(method, params):
    return protocol.encode_message(method, params)


def bars_message(bars, method="timescale_update"):
    series = {"s1": {"s": [{"i": i, "v": list(b)} for i, b in enumerate(bars)]}}
    return call(method, ["cs_x", series])


class FakeWebSocket:
    """Replays scripted server messages and records what the client sent."""

    def __init__(self, incoming):
        self.incoming = list(incoming)
        self.sent = []
        self.closed = False

    def send(self, data):
        self.sent.append(data)

    def recv(self):
        return self.incoming.pop(0) if self.incoming else ""

    def close(self):
        self.closed = True

    def sent_methods(self):
        out = []
        for raw in self.sent:
            for p in protocol.split_frames(raw):
                msg = protocol.decode_payload(p)
                out.append(msg["m"] if msg else p)
        return out


def make_connector(ws, **kwargs):
    kwargs.setdefault("auth", TradingViewAuth(auth_token="tok"))
    return TradingViewConnector(ws_factory=lambda *a: ws, timeout=5, **kwargs)


class TestProtocol(unittest.TestCase):
    def test_encode_and_split_round_trip(self):
        raw = call("a", [1]) + call("b", ["~m~tricky~m~"]) + protocol.frame("~h~7")
        payloads = protocol.split_frames(raw)
        self.assertEqual(len(payloads), 3)
        self.assertEqual(json.loads(payloads[1])["p"], ["~m~tricky~m~"])
        self.assertTrue(protocol.is_heartbeat(payloads[2]))

    def test_split_rejects_garbage(self):
        with self.assertRaises(ValueError):
            protocol.split_frames("not a frame")

    def test_extract_bars_without_volume(self):
        msg = json.loads(protocol.split_frames(bars_message([(1700000000, 1, 2, 0.5, 1.5)]))[0])
        self.assertEqual(protocol.extract_bars(msg), [(1700000000.0, 1.0, 2.0, 0.5, 1.5, 0.0)])

    def test_session_id_format(self):
        sid = protocol.generate_session_id("cs")
        self.assertRegex(sid, r"^cs_[a-z]{12}$")


class TestUtils(unittest.TestCase):
    def test_intervals(self):
        cases = {"1m": "1", "15m": "15", "1h": "60", "4h": "240", "1D": "1D",
                 "1d": "1D", "1W": "1W", "1M": "1M", "3mo": "3M"}
        for tf, expected in cases.items():
            self.assertEqual(to_tv_interval(tf), expected, tf)

    def test_bad_timeframe(self):
        for tf in ("", "abc", "0m", "5x"):
            with self.assertRaises(ValueError):
                parse_timeframe(tf)

    def test_symbols(self):
        self.assertEqual(normalize_symbol("eurusd", "oanda"), "OANDA:EURUSD")
        self.assertEqual(normalize_symbol("NASDAQ:AAPL", "NYSE"), "NASDAQ:AAPL")
        self.assertTrue(validate_symbol("BINANCE:BTCUSDT"))
        self.assertTrue(validate_symbol("BRK.B"))
        self.assertFalse(validate_symbol(""))
        self.assertFalse(validate_symbol("BAD SYMBOL"))


class TestFetch(unittest.TestCase):
    BARS = [
        (1700000000, 1.10, 1.12, 1.09, 1.11, 100),
        (1700086400, 1.11, 1.13, 1.10, 1.12, 200),
        (1700172800, 1.12, 1.14, 1.11, 1.13, 300),
    ]

    def test_fetch_parses_bars_and_answers_heartbeat(self):
        ws = FakeWebSocket([
            protocol.frame('{"session_id":"x","timestamp":1}'),  # hello
            call("symbol_resolved", ["cs_x", "symbol_1", {}]),
            bars_message(self.BARS[:2]) + protocol.frame("~h~1"),
            bars_message([self.BARS[1][:5] + (250,), self.BARS[2]], method="du"),
            call("series_completed", ["cs_x", "s1", "streaming"]),
        ])
        df = make_connector(ws).get_chart_data("EURUSD", "1D", 3, exchange="OANDA")

        self.assertEqual(list(df.columns), ["timestamp", "open", "high", "low", "close", "volume"])
        self.assertEqual(len(df), 3)
        self.assertEqual(list(df["volume"]), [100, 250, 300])  # update replaced bar 2
        self.assertEqual(str(df["timestamp"].dt.tz), "UTC")
        self.assertTrue(ws.closed)

        methods = ws.sent_methods()
        self.assertEqual(methods[:4], ["set_auth_token", "chart_create_session",
                                       "resolve_symbol", "create_series"])
        self.assertIn("~h~1", methods)
        create = json.loads(protocol.split_frames(ws.sent[3])[0])
        self.assertEqual(create["p"][4:], ["1D", 3])
        resolve = json.loads(protocol.split_frames(ws.sent[2])[0])
        self.assertIn('"symbol":"OANDA:EURUSD"', resolve["p"][2])

    def test_symbol_error_raises(self):
        ws = FakeWebSocket([call("symbol_error", ["cs_x", "symbol_1", "invalid symbol"])])
        with self.assertRaises(TradingViewError):
            make_connector(ws).get_chart_data("NOPE", "1D", 10)
        self.assertTrue(ws.closed)

    def test_connection_closed_raises(self):
        ws = FakeWebSocket([bars_message(self.BARS)])
        with self.assertRaises(TradingViewError):
            make_connector(ws).get_chart_data("EURUSD", "1D", 3)

    def test_limit_validation(self):
        conn = TradingViewConnector(offline=True)
        for bad in (0, 5001):
            with self.assertRaises(ValueError):
                conn.get_chart_data("EURUSD", "1D", bad)


class TestOfflineAndExport(unittest.TestCase):
    def setUp(self):
        self.connector = TradingViewConnector(offline=True)
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_data_is_consistent(self):
        df = self.connector.get_chart_data("EURUSD", "1h", 50)
        self.assertEqual(len(df), 50)
        self.assertTrue((df["high"] >= df[["open", "close"]].max(axis=1)).all())
        self.assertTrue((df["low"] <= df[["open", "close"]].min(axis=1)).all())

    def test_export_csv_and_json(self):
        csv_path = os.path.join(self.tmp.name, "out.csv")
        json_path = os.path.join(self.tmp.name, "out.json")
        self.assertEqual(self.connector.export_to_csv("EURUSD", "1D", 10, csv_path), csv_path)
        self.connector.export_to_json("EURUSD", "1D", 10, json_path)
        with open(csv_path) as f:
            self.assertEqual(len(f.readlines()), 11)
        with open(json_path) as f:
            records = json.load(f)
        self.assertEqual(len(records), 10)
        self.assertIn("T", records[0]["timestamp"])  # ISO dates, not epoch ms


class TestAuth(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_anonymous(self):
        auth = TradingViewAuth()
        self.assertFalse(auth.is_authenticated())
        self.assertEqual(auth.get_token(), "unauthorized_user_token")

    def test_sign_in_success_is_cached(self):
        http = mock.Mock()
        http.post.return_value.json.return_value = {"user": {"auth_token": "abc"}}
        auth = TradingViewAuth("u", "p", session=http)
        self.assertEqual(auth.get_token(), "abc")
        self.assertEqual(auth.get_token(), "abc")
        self.assertEqual(http.post.call_count, 1)

    def test_sign_in_error(self):
        http = mock.Mock()
        http.post.return_value.json.return_value = {"error": "2FA required"}
        with self.assertRaises(AuthenticationError):
            TradingViewAuth("u", "p", session=http).get_token()


if __name__ == "__main__":
    unittest.main()
