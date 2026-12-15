"""End-to-end backtest orchestration."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import RunConfig
from .data import DataStore, session_open_close, sessions
from .metrics import breakdown, summarize, trade_table
from .portfolio import run_account
from .strategy import TradeResult, simulate_trade
from .universe import add_rvol, daily_features, prescreen, select

log = logging.getLogger(__name__)
SLIPPAGE_MULTS = (1.0, 2.0)
VARIANTS = ("orb", "null")


@dataclass
class BacktestOutput:
    cfg: RunConfig
    selections: pd.DataFrame
    trades: dict[tuple[str, float], list[TradeResult]]
    summaries: dict[str, dict]
    tables: dict[str, pd.DataFrame]
    data_notes: list[str]


def simulate_all(sel: pd.DataFrame, minute_lookup, cfg: RunConfig) -> dict[tuple[str, float], list[TradeResult]]:
    out: dict[tuple[str, float], list[TradeResult]] = {(v, m): [] for v in VARIANTS for m in SLIPPAGE_MULTS}
    s = cfg.strategy
    for day, rows in sel.groupby("date"):
        day = pd.Timestamp(day)
        open_utc, _ = session_open_close(day)
        or_end = open_utc + pd.Timedelta(minutes=s.or_minutes)
        bars = minute_lookup(day, sorted(rows["symbol"].unique()))
        for _, row in rows.iterrows():
            b = bars[bars["symbol"] == row["symbol"]]
            for v in VARIANTS:
                for m in SLIPPAGE_MULTS:
                    t = simulate_trade(row, b, s, or_end, slippage_mult=m, variant=v)
                    if t is not None:
                        out[(v, m)].append(t)
    return out


def account_runs(trades, cfg: RunConfig, sess: pd.DatetimeIndex) -> tuple[dict, dict]:
    summaries, tables = {}, {}
    acct = cfg.account
    for (v, m), ts in trades.items():
        key = f"{v}_slip{m:g}x"
        books = [(key, acct, ts)]
        if acct.shorts_paper_only:
            short_book = acct.with_(name=acct.name + "_short_paper_book", cash_account=False,
                                    max_leverage=1.0)
            books = [(key + "_long_cash", acct, [t for t in ts if t.direction > 0]),
                     (key + "_short_paper", short_book, [t for t in ts if t.direction < 0])]
        for k, a, tlist in books:
            res = run_account(tlist, cfg.strategy, a, sess)
            tt = trade_table(res)
            s = summarize(tt, res.equity)
            s["skipped"] = pd.Series([r for _, r in res.skipped]).value_counts().to_dict()
            s["gfv_count"] = res.gfv_count
            summaries[k] = s
            tables[k] = tt
    return summaries, tables


def run(cfg: RunConfig, store: DataStore) -> BacktestOutput:
    s = cfg.strategy
    sess = sessions(cfg.start, cfg.end)
    notes: list[str] = []

    daily = store.daily(cfg.start, cfg.end)
    feat = daily_features(daily, s)

    # Opening-range bars are needed for the RVOL lookback before the start too.
    pad = sessions((pd.Timestamp(cfg.start) - pd.Timedelta(days=40)).date().isoformat(), cfg.end)
    pre = prescreen(feat, s)
    pre_by_day = {d: g["symbol"].tolist() for d, g in pre.groupby("date")}
    parts = []
    for n, day in enumerate(pad):
        if n % 20 == 0:
            log.info("opening-range bars: session %d/%d", n, len(pad))
        d = pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day)
        syms = pre_by_day.get(d, [])
        if syms:
            parts.append(store.or_bars(d, syms, s.or_minutes))
    or_all = pd.concat(parts, ignore_index=True)
    or_rv = add_rvol(or_all, s)
    test_days = set(pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo else pd.Timestamp(d) for d in sess)
    or_rv = or_rv[or_rv["date"].isin(test_days)]
    sel = select(feat, or_rv, s)
    days_without = len(test_days) - sel["date"].nunique()
    if days_without:
        notes.append(f"{days_without} of {len(test_days)} sessions had no qualifying stock in play.")

    trades = simulate_all(sel, store.minute_bars, cfg)
    summaries, tables = account_runs(trades, cfg, sess)
    return BacktestOutput(cfg, sel, trades, summaries, tables, notes)


def _git_rev() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "uncommitted"


def write_report(out: BacktestOutput, outdir: str | Path) -> Path:
    outdir = Path(outdir)
    tag = f"{out.cfg.account.name}_{out.cfg.start}_{out.cfg.end}_{out.cfg.hash()}"
    run_dir = outdir / tag
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps(out.cfg.to_dict(), indent=2))
    for k, tt in out.tables.items():
        tt.to_csv(run_dir / f"trades_{k}.csv", index=False)

    lines = [f"# Backtest report: {tag}", "",
             f"- Config hash: `{out.cfg.hash()}`  ·  code: `{_git_rev()}`",
             f"- Period: {out.cfg.start} to {out.cfg.end}  ·  feed: {out.cfg.strategy.feed}  ·  account: {out.cfg.account.name}",
             f"- Stock-days selected: {len(out.selections)}", "",
             "## Caveats (read first)",
             "- Simulated fills. 1-minute bars can't show intrabar order, so an entry bar that also touches the stop counts as a loss.",
             "- Survivorship: limited to symbols Alpaca's asset list still contains (active + inactive). Some delisted names may be missing.",
             "- ETFs/funds are excluded by a name heuristic, which is imperfect.",
             "- Rules tagged UNVERIFIED in config.py come from secondary summaries of the paper and may differ from it.",
             "- Past results don't predict future results. This is research, not a recommendation.",
             *[f"- {n}" for n in out.data_notes], "",
             "## Summary", ""]
    keys = ["trades", "win_rate", "expectancy_R_net", "expectancy_R_95ci", "profit_factor",
            "total_pnl_$", "total_costs_$", "end_equity_$", "cagr", "sharpe", "max_drawdown",
            "pct_size_limited_by_buying_power", "gfv_count"]
    lines.append("| run | " + " | ".join(keys) + " |")
    lines.append("|---" * (len(keys) + 1) + "|")
    for k, sm in out.summaries.items():
        vals = []
        for key in keys:
            v = sm.get(key, "")
            if isinstance(v, float):
                v = f"{v:.3f}"
            elif isinstance(v, tuple):
                v = f"[{v[0]:.3f}, {v[1]:.3f}]"
            vals.append(str(v))
        lines.append(f"| {k} | " + " | ".join(vals) + " |")
    lines += ["", "## Breakdowns (orb, 1x slippage)", ""]
    for k, tt in out.tables.items():
        if not k.startswith("orb_slip1x") or tt.empty:
            continue
        tt = tt.assign(year=pd.to_datetime(tt["date"]).dt.year)
        for by in ("side", "year", "exit_reason"):
            lines += [f"### {k} by {by}", "", "```", breakdown(tt, by).to_string(float_format=lambda x: f'{x:.3f}'), "```", ""]
    lines += ["## Skipped trades", ""]
    for k, sm in out.summaries.items():
        lines.append(f"- {k}: {sm.get('skipped')}")
    p = run_dir / "report.md"
    p.write_text("\n".join(lines))
    return p
