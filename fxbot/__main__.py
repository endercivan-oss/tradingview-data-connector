"""Command line for the forex bot.

  python -m fxbot search                       # test every strategy, pick the best
  python -m fxbot backtest --pair EURUSD       # detailed backtest of the chosen strategy
  python -m fxbot signal --balance 10000       # is there a trade right now?
  python -m fxbot download --pair EURUSD       # refresh data (needs TWELVE_DATA_API_KEY)
  python -m fxbot research-brief               # what the weekly research loop reads first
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
    """The strategy to trade: the current version if the registry exists, else the search winner."""
    from . import versions
    reg = versions.load()
    cur = versions.current(reg)
    with open(WINNER) as f:
        w = json.load(f)
    if cur and cur["strategy"] == w["strategy"]:
        w["params"] = {**w["params"], **cur["change"]}
        w["version"] = cur["id"]
        w["approved"] = cur["result"]["approved"]
        w["score"] = cur["result"]["score"]
    return w


def cmd_versions(args):
    from . import versions
    reg = versions.load()
    if not reg["versions"]:
        print("No versions yet. Run: python -m fxbot experiment --init")
        return
    for v in reg["versions"]:
        r = v["result"]
        mark = "*" if v["id"] == reg["current"] else " "
        print(f"{mark} {v['id']:<4} {v['status']:<10} {r['score']}/8  WF {r['walk_forward_r']:+6.1f}R  "
              f"PF {r['profit_factor']:.2f}  loss chance {r['mc_loss_prob']:.0%}  change {v['change'] or '-'}")
        print(f"       hypothesis: {v['hypothesis']}")
        if v.get("verdict"):
            print(f"       verdict: {v['verdict']}")
    print("\n* = current version. Approved for real money only at 8/8.")


def cmd_experiment(args):
    from . import versions
    pairs = load_pairs(args.data, args.timeframe)
    w = json.load(open(WINNER))
    reg = versions.init(w["strategy"], pairs)
    if args.init:
        print(f"Registry ready; current version {reg['current']}.")
        return
    if not args.change or not args.hypothesis:
        raise ValueError("--change and --hypothesis are required")
    e = versions.experiment(json.loads(args.change), args.hypothesis, pairs)
    print(f"{e['id']}: {e['status'].upper()} - {e['verdict']}")
    r = e["result"]
    print(f"  {r['score']}/8 checks, walk-forward {r['walk_forward_r']:+.1f}R, PF {r['profit_factor']:.2f}, "
          f"chance of loss {r['mc_loss_prob']:.0%}")


def cmd_research_brief(args):
    from .research import brief
    print(brief(load_pairs(args.data, args.timeframe)))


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
                       risk_pct=args.risk, breakeven_r=params.get("breakeven_r"),
                           max_bars=params.get("max_bars"))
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


VALIDATION = os.path.join(ROOT, "fxbot", "validation.json")


def cmd_validate(args):
    from .validate import memory_insights, trade_memory, validate
    pairs = load_pairs(args.data, args.timeframe)
    names = [args.strategy] if args.strategy else list(STRATEGIES)
    summary = {}
    for name in names:
        v = validate(name, pairs)
        print(f"\n{name}: {'APPROVED' if v.approved else 'rejected'} ({v.score}/{len(v.checks)} checks)  {v.params}")
        for c in v.checks:
            print(f"  {'PASS' if c.passed else 'FAIL'}  {c.name}: {c.value}")
        print("  walk-forward folds: " + ", ".join(f"{f['test_from']}..{f['test_to']} {f['total_r']:+.1f}R"
                                                    for f in v.folds))
        mc = v.monte_carlo
        print(f"  Monte Carlo: median {mc['median_return']:+.1f}%, worst 5% {mc['p5_return']:+.1f}%")
        for line in memory_insights(v.trades):
            print(f"  * {line}")
        os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
        trade_memory(v.trades).to_csv(os.path.join(ROOT, "reports", f"trade_memory_{name}.csv"), index=False)
        summary[name] = {"approved": v.approved, "score": v.score, "params": v.params,
                         "checks": [c.__dict__ for c in v.checks], "folds": v.folds, "monte_carlo": mc}
    if not args.strategy:
        with open(VALIDATION, "w") as f:
            json.dump(summary, f, indent=2)
        approved = [n for n, s in summary.items() if s["approved"]]
        print(f"\nApproved: {', '.join(approved) or 'none'}. Saved to {os.path.relpath(VALIDATION)}; "
              f"trade memory in reports/.")


def cmd_trade(args):
    from .oanda import OandaClient
    from .trader import Trader
    _load_env()
    w = _winner()
    if not w.get("approved"):
        print(f"WARNING: {w['strategy']} {w.get('version', '')} has not passed strict validation "
              f"({w.get('score', '?')}/8). Demo trading only; not fit for real money.")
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
    v = sub.add_parser("validate", help="strict tests: walk-forward, Monte Carlo, robustness")
    v.add_argument("--strategy", choices=sorted(STRATEGIES))
    sub.add_parser("versions", help="list strategy versions and experiments")
    x = sub.add_parser("experiment", help="test one change against the current version")
    x.add_argument("--init", action="store_true", help="create v1 from the search winner")
    x.add_argument("--change", help='JSON, e.g. \'{"breakeven_r": 1.0}\'')
    x.add_argument("--hypothesis", help="why this change should help")
    sub.add_parser("research-brief", help="summary for the weekly research loop")
    sub.add_parser("account", help="show the OANDA demo account")
    t = sub.add_parser("trade", help="trade the best strategy on the OANDA demo account")
    t.add_argument("--pairs", help="comma-separated, default: all pairs in data/")
    t.add_argument("--dry-run", action="store_true", help="log signals without placing orders")
    t.add_argument("--once", action="store_true", help="run one cycle and exit")
    args = p.parse_args(argv)
    handlers = {"search": cmd_search, "backtest": cmd_backtest, "signal": cmd_signal, "download": cmd_download,
     "account": cmd_account, "trade": cmd_trade, "validate": cmd_validate,
     "versions": cmd_versions, "experiment": cmd_experiment,
     "research-brief": cmd_research_brief}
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
