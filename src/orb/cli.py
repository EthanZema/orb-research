"""Command line: `orb check` (data access) and `orb backtest`."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .alpaca import AlpacaClient, AlpacaError
from .backtest import run, write_report
from .config import GENERIC_CASH_ACCOUNT, PAPER_REPLICATION, RunConfig, StrategyConfig
from .data import DataStore

ACCOUNTS = {"paper_replication": PAPER_REPLICATION, "generic_cash_account": GENERIC_CASH_ACCOUNT}


def check(feed: str) -> int:
    """Ask Alpaca for a few known bars and report what this account can see."""
    c = AlpacaClient(feed=feed)
    try:
        df = c.bars(["SPY"], "1Min", "2024-03-01T14:30:00Z", "2024-03-01T14:34:59Z")
    except AlpacaError as e:
        print(f"FAILED ({feed}): {e}")
        return 1
    print(f"OK ({feed}): {len(df)} SPY 1-min bars for 2024-03-01 09:30-09:35 ET")
    print(df.to_string(index=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="orb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--feed", default="sip")
    b = sub.add_parser("backtest")
    b.add_argument("--start", required=True)
    b.add_argument("--end", required=True)
    b.add_argument("--account", choices=list(ACCOUNTS), default="paper_replication")
    b.add_argument("--config", help="JSON file overriding strategy/account fields")
    b.add_argument("--set", action="append", default=[], help="strategy override, e.g. top_n=10")
    b.add_argument("--data", default="data")
    b.add_argument("--out", default="reports")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.cmd == "check":
        return check(args.feed)

    if args.config:
        cfg = RunConfig.from_file(args.config)
    else:
        cfg = RunConfig(strategy=StrategyConfig(), account=ACCOUNTS[args.account])
    overrides = {}
    for kv in args.set:
        k, v = kv.split("=", 1)
        overrides[k] = json.loads(v) if v not in ("sip", "iex", "split", "raw", "all") else v
    cfg = RunConfig(strategy=cfg.strategy.with_(**overrides), account=cfg.account,
                    start=args.start, end=args.end)
    store = DataStore(args.data, AlpacaClient(feed=cfg.strategy.feed, adjustment=cfg.strategy.adjustment))
    out = run(cfg, store)
    path = write_report(out, args.out)
    print(f"report: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
