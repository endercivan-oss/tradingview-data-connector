"""Command line for the forex bot.

  python -m fxbot search                       # test every strategy, pick the best
  python -m fxbot backtest --pair EURUSD       # detailed backtest of the chosen strategy
  python -m fxbot signal --balance 10000       # is there a trade right now?
  python -m fxbot download --pair EURUSD       # refresh data (needs TWELVE_DATA_API_KEY)
  python -m fxbot account                      # check the OANDA demo connection
  python -m fxbot trade --dry-run              # run on OANDA demo without placing orders
  python -m fxbot trade                        # run on OANDA demo, placing orders
"""

import argparse
import json
import os
import sys

from .backtest import load_csv, run_backtest
from .search import load_pairs, save_winner, search
from .strategies import STRATEGIES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
WINNER = os.path.join(ROOT, "fxbot", "winner.json")


def _fmt(s: dict) -> str:
    return (f"{s['trades']:4d} trades  win {s['win_rate']:4.0f}%  {s['total_r']:+6.1f}R  "
            f"PF {s['profit_factor']:4.2f}  return {s['return_pct']:+6.1f}%  max DD {s['max_dd_pct']:4.1f}%")


def _winner():
    with open(WINNER) as f:
        return json.load(f)


def cmd_search(args):
    pairs = load_pairs(args.data, args.timeframe)
    results = search(pairs, args.split, args.risk)
    print(f"Pairs: {', '.join(pairs)}  |  tuned on first {args.split:.0%}, judged on the rest\n")
    for c in results:
        print(f"{'PASS' if c.passes else 'fail'}  {c.name:<18} {c.params}")
        print(f"      tuning data: {_fmt(c.in_sample)}")
        print(f"      unseen data: {_fmt(c.out_sample)}")
    best = results[0]
    if best.passes:
        save_winner(best, WINNER, args.split)
        print(f"\nBest: {best.name}. Saved to {os.path.relpath(WINNER)}")
    else:
        print("\nNo strategy passed. Nothing saved: don't trade any of these.")


def cmd_backtest(args):
    w = _winner()
    name, params = args.strategy or w["strategy"], dict(w["params"])
    if args.strategy and args.strategy != w["strategy"]:
        params = {"stop_atr": 2.0, "rr": 2.0}
    df = load_csv(os.path.join(args.data, f"{args.pair.upper()}_{args.timeframe}.csv"))
    res = run_backtest(df, STRATEGIES[name](df, **params), args.pair, params["stop_atr"], params["rr"],
                       risk_pct=args.risk)
    print(f"{name} on {args.pair.upper()} {args.timeframe}, {df.index[0]:%Y-%m-%d} to {df.index[-1]:%Y-%m-%d}")
    print(_fmt(res.stats()))
    if args.trades:
        rows = [{"direction": "buy" if t.direction == 1 else "sell", "entry_time": t.entry_time,
                 "entry": t.entry, "stop": t.stop, "target": t.target, "exit_time": t.exit_time,
                 "exit": t.exit, "reason": t.reason, "r": round(t.r, 3)} for t in res.trades]
        import pandas as pd
        pd.DataFrame(rows).to_csv(args.trades, index=False)
        print(f"Trades written to {args.trades}")


def cmd_signal(args):
    from .signal import current_signal
    w = _winner()
    pairs = [args.pair.upper()] if args.pair else sorted(load_pairs(args.data, args.timeframe))
    for pair in pairs:
        df = load_csv(os.path.join(args.data, f"{pair}_{args.timeframe}.csv"))
        print(current_signal(df, pair, w["strategy"], w["params"], args.balance, args.risk).describe())
    print(f"\nData ends {df.index[-1]}. Run `download` first for an up-to-date signal.")


def cmd_download(args):
    from . import data
    _load_env()
    df = data.download(args.pair, args.timeframe, args.bars)
    # The newest candle may still be forming; drop it.
    df = df.iloc[:-1]
    path = os.path.join(args.data, f"{args.pair.upper()}_{args.timeframe}.csv")
    data.save(df, path)
    print(f"Saved {len(df)} candles to {path} (last closed: {df.index[-1]})")


def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass


def cmd_account(args):
    from .oanda import OandaClient
    _load_env()
    client = OandaClient()
    a = client.account_summary()
    print(f"OANDA practice account {client.account_id}: balance {a['balance']} {a['currency']}, "
          f"open trades {a.get('openTradeCount', '?')}, unrealized P/L {a.get('unrealizedPL', '?')}")
    for t in client.open_trades():
        print(f"  {t['instrument']} {t['currentUnits']} units @ {t['price']}  P/L {t.get('unrealizedPL')}")


def cmd_trade(args):
    from .oanda import OandaClient
    from .trader import Trader
    _load_env()
    w = _winner()
    pairs = args.pairs.split(",") if args.pairs else sorted(load_pairs(args.data, args.timeframe))
    trader = Trader(OandaClient(), w["strategy"], w["params"], pairs, args.timeframe, args.risk,
                    dry_run=args.dry_run, journal=os.path.join(ROOT, "reports", "journal.csv"))
    if args.once:
        trader.run_once()
    else:
        trader.run_forever()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="fxbot", description="BabyPips-style forex strategy bot")
    p.add_argument("--data", default=DATA_DIR, help="folder with PAIR_TF.csv files")
    p.add_argument("--timeframe", default="4h", choices=["1h", "4h", "1d"])
    p.add_argument("--risk", type=float, default=1.0, help="%% of balance risked per trade (default 1)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="test every strategy and pick the best")
    s.add_argument("--split", type=float, default=0.6)
    b = sub.add_parser("backtest", help="backtest one strategy on one pair")
    b.add_argument("--pair", default="EURUSD")
    b.add_argument("--strategy", choices=sorted(STRATEGIES))
    b.add_argument("--trades", help="write every trade to this CSV")
    g = sub.add_parser("signal", help="current signal from the best strategy")
    g.add_argument("--pair")
    g.add_argument("--balance", type=float, default=10_000)
    d = sub.add_parser("download", help="download fresh candles from Twelve Data")
    d.add_argument("--pair", required=True)
    d.add_argument("--bars", type=int, default=5000)
    sub.add_parser("account", help="show the OANDA demo account")
    t = sub.add_parser("trade", help="trade the best strategy on the OANDA demo account")
    t.add_argument("--pairs", help="comma-separated, default: all pairs in data/")
    t.add_argument("--dry-run", action="store_true", help="log signals without placing orders")
    t.add_argument("--once", action="store_true", help="run one cycle and exit")
    args = p.parse_args(argv)
    handlers = {"search": cmd_search, "backtest": cmd_backtest, "signal": cmd_signal, "download": cmd_download,
     "account": cmd_account, "trade": cmd_trade}
    try:
        handlers[args.cmd](args)
    except KeyboardInterrupt:
        print("\nStopped.")
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
