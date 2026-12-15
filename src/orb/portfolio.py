"""Account simulation: position sizing, buying-power limits, settled-cash ledger.

Two kinds of account:
- Margin-style (paper replication): buying power = start-of-day equity x max_leverage.
- Cash account: buys use settled cash only. Sale proceeds settle after
  `settlement_days` sessions (T+1) and can't be reused before then. That
  makes Good Faith Violations impossible by construction; we still check
  for them and count any that would occur.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .config import AccountConfig, StrategyConfig
from .data import CAL
from .strategy import TradeResult


@dataclass
class Fill:
    trade: TradeResult
    shares: int
    cost: float
    pnl: float
    limit: str  # which constraint set the size: "risk" or "buying_power"


@dataclass
class AccountResult:
    fills: list[Fill] = field(default_factory=list)
    skipped: list[tuple[TradeResult, str]] = field(default_factory=list)
    equity: pd.Series | None = None
    gfv_count: int = 0


def _costs(cfg: StrategyConfig, shares: int, entry_px: float, exit_px: float, direction: int) -> float:
    commission = 2 * shares * cfg.commission_per_share
    sell_px = exit_px if direction > 0 else entry_px
    fees = cfg.sec_fee_rate * shares * sell_px + cfg.taf_per_share * shares
    return commission + fees


def run_account(trades: list[TradeResult], scfg: StrategyConfig, acfg: AccountConfig,
                sessions: pd.DatetimeIndex) -> AccountResult:
    res = AccountResult()
    by_day: dict[pd.Timestamp, list[TradeResult]] = {}
    for t in trades:
        by_day.setdefault(pd.Timestamp(t.date), []).append(t)

    equity = acfg.starting_equity          # margin account: cash + realized P&L
    settled = acfg.starting_equity         # cash account
    pending: list[tuple[pd.Timestamp, float]] = []
    curve = {}

    for day in sessions:
        day = pd.Timestamp(day).tz_localize(None) if pd.Timestamp(day).tzinfo else pd.Timestamp(day)
        if acfg.cash_account:
            still = []
            for when, amt in pending:
                if when <= day:
                    settled += amt
                else:
                    still.append((when, amt))
            pending = still
            sod_equity = settled + sum(a for _, a in pending)
        else:
            sod_equity = equity

        todays = by_day.get(day, [])
        # Events in time order. At one timestamp: other trades' exits free up
        # buying power first (order 0), then entries (1). A trade stopped in its
        # own entry bar exits after its entry (2).
        events = [(t.entry_ts, 1, i, 1) for i, t in enumerate(todays)] + \
                 [(t.exit_ts, 2 if t.exit_ts == t.entry_ts else 0, i, 0) for i, t in enumerate(todays)]
        events.sort(key=lambda e: (e[0], e[1]))
        open_pos: dict[int, Fill] = {}
        open_gross = 0.0
        realized_today = 0.0
        n_today = 0
        bought_with_unsettled: set[int] = set()

        for _, _, i, kind in events:
            t = todays[i]
            if kind == 1:
                if acfg.max_trades_per_day is not None and n_today >= acfg.max_trades_per_day:
                    res.skipped.append((t, "max_trades_per_day")); continue
                if acfg.max_daily_loss_pct is not None and realized_today <= -acfg.max_daily_loss_pct * sod_equity:
                    res.skipped.append((t, "daily_loss_limit")); continue
                if acfg.cash_account and t.direction < 0:
                    res.skipped.append((t, "short_not_allowed_in_cash_account")); continue
                risk_shares = math.floor(sod_equity * acfg.risk_pct / t.planned_risk_ps)
                if acfg.cash_account:
                    capacity = settled
                else:
                    capacity = sod_equity * acfg.max_leverage - open_gross
                cap_shares = math.floor(max(capacity, 0.0) / t.entry_px)
                shares = min(risk_shares, cap_shares)
                if shares < 1:
                    res.skipped.append((t, "risk_too_small" if risk_shares < 1 else "no_buying_power")); continue
                cost = _costs(scfg, shares, t.entry_px, t.exit_px, t.direction)
                f = Fill(t, shares, cost, shares * t.pnl_ps - cost,
                         "risk" if shares == risk_shares else "buying_power")
                open_pos[i] = f
                open_gross += shares * t.entry_px
                n_today += 1
                if acfg.cash_account:
                    if settled < shares * t.entry_px:
                        bought_with_unsettled.add(i)
                    settled -= shares * t.entry_px
            else:
                f = open_pos.pop(i, None)
                if f is None:
                    continue
                open_gross -= f.shares * t.entry_px
                realized_today += f.pnl
                res.fills.append(f)
                if acfg.cash_account:
                    if i in bought_with_unsettled:
                        res.gfv_count += 1
                    proceeds = f.shares * t.entry_px + f.pnl  # = sale value net of all costs
                    settle_day = CAL.session_offset(day, acfg.settlement_days)
                    pending.append((pd.Timestamp(settle_day).tz_localize(None)
                                    if pd.Timestamp(settle_day).tzinfo else pd.Timestamp(settle_day), proceeds))
                else:
                    equity += f.pnl

        if open_pos:
            raise RuntimeError(f"{len(open_pos)} position(s) left open at end of {day.date()}")
        curve[day] = (settled + sum(a for _, a in pending)) if acfg.cash_account else equity

    res.equity = pd.Series(curve, name="equity")
    return res
